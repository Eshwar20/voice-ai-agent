from fastapi import FastAPI, Request, Response
import logging
from app.voice_handler import get_ai_response
from databse.db import init_database
from databse.db import get_all_technicians, find_technician, get_all_appointments

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

@app.get("/")
async def root():
    return {"status": "running"}

@app.post("/voice/incoming")
async def incoming_call(request: Request):
    form = await request.form()
    caller = form.get('From')
    logger.info(f"📞 Call from: {caller}")
    
    twiml = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Gather input="speech" action="/voice/process" method="POST" timeout="5" speechTimeout="auto" hints="washer, dryer, refrigerator, dishwasher, oven, television">
        <Say voice="Polly.Joanna">
            Hello! Thank you for calling  Home Services. 
            What appliance are you having trouble with?
        </Say>
    </Gather>
    <Redirect>/voice/incoming</Redirect>
</Response>"""
    
    return Response(content=twiml, media_type="application/xml")

@app.post("/voice/process")
async def process_speech(request: Request):
    form = await request.form()
    user_speech = form.get('SpeechResult', '')
    caller = form.get('From', 'unknown')
    
    logger.info(f"🎤 User ({caller}): {user_speech}")
    
    if not user_speech:
        twiml = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Gather input="speech" action="/voice/process" method="POST" timeout="5" speechTimeout="auto">
        <Say voice="Polly.Joanna">I didn't catch that. Which appliance needs help?</Say>
    </Gather>
    <Redirect>/voice/incoming</Redirect>
</Response>"""
        return Response(content=twiml, media_type="application/xml")
    
    ai_response = get_ai_response(caller, user_speech)
    
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Gather input="speech" action="/voice/process" method="POST" timeout="5" speechTimeout="auto">
        <Say voice="Polly.Joanna">{ai_response}</Say>
    </Gather>
    <Say voice="Polly.Joanna">Thank you for calling. Goodbye!</Say>
</Response>"""
    
    return Response(content=twiml, media_type="application/xml")

@app.get("/health")
async def health():
    return {"status": "healthy"}

@app.get("/test/technicians")
async def test_technicians():
    """Test endpoint to see all technicians"""
    return {"technicians": get_all_technicians()}

@app.get("/test/appointments")
async def test_appointments():
    """Test endpoint to see all booked appointments"""
    return {"appointments": get_all_appointments()}

@app.get("/test/find/{zip_code}/{appliance}")
async def test_find(zip_code: str, appliance: str):
    """Test finding a technician"""
    result = find_technician(zip_code, appliance)
    return {"result": result}