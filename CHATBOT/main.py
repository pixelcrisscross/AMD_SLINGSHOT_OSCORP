import os
import base64
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types

# Initialize FastAPI
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, replace "*" with your website domains
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize the new SDK client 
# It automatically picks up the GEMINI_API_KEY environment variable
client = genai.Client()

def get_ambient_response(contents: list, system_instruction: str) -> dict:
    """Helper function to call Gemini and return text."""
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction
        )
    )
    
    # Just return the text. We will handle the voice on the frontend!
    return {"text": response.text, "audio_base64": ""}

# --- SUB-AGENTS ---

def text_agent(prompt: str) -> dict:
    """Handles standard text-based educational queries."""
    system_instruction = "You are an expert, encouraging tutor. Explain concepts simply and clearly as if we are on a voice call."
    return get_ambient_response([prompt], system_instruction)

def image_agent(image_bytes: bytes, mime_type: str, prompt: str) -> dict:
    """Handles visual questions like 'explain this diagram'."""
    system_instruction = "You are a visual learning expert. Analyze the provided image and explain it to the student conversationally."
    image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
    
    # Combine image and prompt (or a default prompt if none provided)
    contents = [image_part, prompt] if prompt else [image_part, "Please explain what is in this image."]
    return get_ambient_response(contents, system_instruction)

def voice_agent(audio_bytes: bytes, mime_type: str, prompt: str) -> dict:
    """Handles audio files natively."""
    system_instruction = "You are a conversational tutor. Listen to the student's audio and respond naturally."
    audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
    
    contents = [audio_part, prompt] if prompt else [audio_part]
    return get_ambient_response(contents, system_instruction)


# --- ORCHESTRATOR ---

@app.post("/chat")
async def orchestrator(
    message: str = Form(""), 
    file: UploadFile = File(None)
):
    """
    The Orchestrator decides which agent to call based on the inputs provided.
    """
    try:
        if file:
            contents = await file.read()
            mime_type = file.content_type
            
            # Route based on file type
            if mime_type.startswith("image/"):
                result = image_agent(contents, mime_type, message)
            
            # Browsers often record audio as video/webm or audio/webm
            elif mime_type.startswith("audio/") or "webm" in mime_type:
                result = voice_agent(contents, mime_type, message)
            else:
                raise HTTPException(status_code=400, detail=f"Unsupported file type: {mime_type}")
                
        elif message:
            # Route to text agent if it's purely a text query
            result = text_agent(message)
        else:
            raise HTTPException(status_code=400, detail="Please provide a message or a file.")

        return {
            "status": "success", 
            "text": result["text"],
            "audio_base64": result["audio_base64"]
        }

    except Exception as e:
        return {"status": "error", "message": str(e)}

# Run this using: uvicorn main:app --reload