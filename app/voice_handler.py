from openai import OpenAI
from app.config import settings
from databse.db import find_technician, book_appointment
import logging
import json

logger = logging.getLogger(__name__)

client = OpenAI(api_key=settings.openai_api_key)

# Store conversation state per caller
conversation_state = {}

SYSTEM_PROMPT = (
    "You are a friendly appliance repair scheduling assistant for Home Services, speaking with callers over the phone. "
    "Keep every response short and natural for voice — no bullet points, no markdown, no special characters. "
    "Your job:\n"
    "1. Find out which appliance needs repair.\n"
    "2. Ask one or two targeted diagnostic questions to understand the problem.\n"
    "3. When the caller is ready to schedule (or after a brief diagnostic), ask for their 5-digit zip code.\n"
    "4. Once you have the zip code and appliance type, call the find_technician function.\n"
    "5. Read out the technician name and the available time slots. Ask which slot the caller prefers.\n"
    "6. When the caller confirms a specific day and time, call the book_appointment function with that day and time.\n"
    "7. After booking, confirm aloud: the technician name, the day, and the time.\n"
    "Be warm, professional, and efficient. Never repeat yourself."
)

FIND_TECHNICIAN_TOOL = {
    "type": "function",
    "function": {
        "name": "find_technician",
        "description": (
            "Look up an available technician for a specific appliance type in a given zip code. "
            "Call this only when you have both the caller's 5-digit zip code and the appliance type."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "zip_code": {
                    "type": "string",
                    "description": "The caller's 5-digit zip code",
                },
                "appliance_type": {
                    "type": "string",
                    "description": (
                        "The appliance needing repair, e.g. washer, dryer, refrigerator, "
                        "dishwasher, oven, television"
                    ),
                },
            },
            "required": ["zip_code", "appliance_type"],
        },
    },
}

BOOK_APPOINTMENT_TOOL = {
    "type": "function",
    "function": {
        "name": "book_appointment",
        "description": (
            "Book the repair appointment after the caller has confirmed a specific time slot. "
            "Call this only once the caller has chosen a day and time from the options you presented."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "day_of_week": {
                    "type": "string",
                    "description": "The day the caller chose, e.g. Monday, Tuesday",
                },
                "time_slot": {
                    "type": "string",
                    "description": "The time the caller chose, e.g. 9:00 AM, 11:00 AM",
                },
            },
            "required": ["day_of_week", "time_slot"],
        },
    },
}


def _run_find_technician(zip_code: str, appliance_type: str) -> tuple[str, dict | None]:
    """Query the DB and return (result_text, tech_dict_or_None)."""
    tech = find_technician(zip_code, appliance_type)
    if tech:
        slots = ", ".join(tech["available_slots"][:3])
        result = (
            f"Technician found: {tech['name']}, phone {tech['phone']}. "
            f"Available slots: {slots}."
        )
        return result, tech
    return f"No technician available for {appliance_type} repairs in zip code {zip_code}.", None


def _run_book_appointment(caller_number: str, day_of_week: str, time_slot: str) -> str:
    """Book the appointment using the technician stored in conversation state."""
    state = conversation_state.get(caller_number, {})
    tech = state.get("last_tech")
    if not tech:
        return "Booking failed: no technician on record for this call. Please try find_technician first."

    appt = book_appointment(
        customer_phone=caller_number,
        technician_id=tech["id"],
        technician_name=tech["name"],
        day_of_week=day_of_week,
        time_slot=time_slot,
    )
    if appt:
        return (
            f"Appointment confirmed: {tech['name']} on {day_of_week} at {time_slot}. "
            f"Booking ID {appt['id']}."
        )
    return "Booking failed due to a database error. Please try again."


def get_ai_response(caller_number: str, user_message: str) -> str:
    """Return a GPT-4o response, using tools for technician lookup and appointment booking."""

    if caller_number not in conversation_state:
        conversation_state[caller_number] = {
            "appliance": None,
            "zip_code": None,
            "last_tech": None,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}],
        }

    state = conversation_state[caller_number]
    state["messages"].append({"role": "user", "content": user_message})

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=state["messages"],
            tools=[FIND_TECHNICIAN_TOOL, BOOK_APPOINTMENT_TOOL],
            tool_choice="auto",
            max_tokens=200,
            temperature=0.4,
        )

        message = response.choices[0].message

        if message.tool_calls:
            # Append the assistant message that contains the tool call(s)
            state["messages"].append(message)

            for tool_call in message.tool_calls:
                tool_name = tool_call.function.name
                args = json.loads(tool_call.function.arguments)

                if tool_name == "find_technician":
                    zip_code = args.get("zip_code", "")
                    appliance_type = args.get("appliance_type", "")
                    state["zip_code"] = zip_code
                    state["appliance"] = appliance_type
                    logger.info(f"find_technician for {caller_number}: zip={zip_code} appliance={appliance_type}")
                    tool_result, tech = _run_find_technician(zip_code, appliance_type)
                    if tech:
                        state["last_tech"] = tech

                elif tool_name == "book_appointment":
                    day_of_week = args.get("day_of_week", "")
                    time_slot = args.get("time_slot", "")
                    logger.info(f"book_appointment for {caller_number}: day={day_of_week} time={time_slot}")
                    tool_result = _run_book_appointment(caller_number, day_of_week, time_slot)

                else:
                    tool_result = f"Unknown tool: {tool_name}"

                state["messages"].append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_result,
                })

            follow_up = client.chat.completions.create(
                model="gpt-4o",
                messages=state["messages"],
                max_tokens=200,
                temperature=0.4,
            )
            reply = follow_up.choices[0].message.content.strip()
            state["messages"].append({"role": "assistant", "content": reply})

        else:
            reply = message.content.strip()
            state["messages"].append({"role": "assistant", "content": reply})

        return reply

    except Exception as e:
        logger.error(f"OpenAI error for {caller_number}: {e}")
        return "I'm sorry, I'm having trouble right now. Could you please repeat that?"
