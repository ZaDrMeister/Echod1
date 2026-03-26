"""
EchoCare Connect - WhatsApp AI Support Assistant for Older Adults with Type 2 Diabetes
MVP Version 1.0

This is a voice-first, WhatsApp-based wellbeing support assistant that:
- Conducts daily check-ins via WhatsApp
- Accepts voice messages and text input
- Logs self-reported glucose values
- Detects missed check-ins and sends gentle follow-ups
- Notifies family members with user consent
- NEVER provides medical advice
"""

import os
import json
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from flask import Flask, request, Response
from twilio.rest import Client
from twilio.twiml.messaging_response import MessagingResponse
import anthropic
from dataclasses import dataclass, asdict
import sqlite3
from pathlib import Path

app = Flask(__name__)

# Configuration
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_NUMBER = os.environ.get("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")

# Initialize clients
anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

# Database setup
DB_PATH = Path("echocare_data.db")


@dataclass
class User:
    """User profile with consent preferences"""
    phone_number: str
    name: str
    preferred_check_in_time: str = "09:00"  # 24hr format
    timezone: str = "UTC"
    family_contacts: List[str] = None
    family_notifications_enabled: bool = False
    created_at: str = None
    
    def __post_init__(self):
        if self.family_contacts is None:
            self.family_contacts = []
        if self.created_at is None:
            self.created_at = datetime.utcnow().isoformat()


@dataclass
class CheckIn:
    """Daily check-in record"""
    user_phone: str
    timestamp: str
    mood: Optional[str] = None
    glucose_reading: Optional[float] = None
    glucose_confirmed: bool = False
    notes: Optional[str] = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow().isoformat()


class Database:
    """Simple SQLite database manager"""
    
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """Initialize database tables"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Users table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    phone_number TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    preferred_check_in_time TEXT,
                    timezone TEXT,
                    family_contacts TEXT,
                    family_notifications_enabled BOOLEAN,
                    created_at TEXT
                )
            """)
            
            # Check-ins table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS check_ins (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_phone TEXT,
                    timestamp TEXT,
                    mood TEXT,
                    glucose_reading REAL,
                    glucose_confirmed BOOLEAN,
                    notes TEXT,
                    FOREIGN KEY (user_phone) REFERENCES users (phone_number)
                )
            """)
            
            # Conversation history table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_phone TEXT,
                    timestamp TEXT,
                    message_type TEXT,
                    content TEXT,
                    is_user_message BOOLEAN,
                    FOREIGN KEY (user_phone) REFERENCES users (phone_number)
                )
            """)
            
            conn.commit()
    
    def save_user(self, user: User):
        """Save or update user profile"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO users VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                user.phone_number,
                user.name,
                user.preferred_check_in_time,
                user.timezone,
                json.dumps(user.family_contacts),
                user.family_notifications_enabled,
                user.created_at
            ))
            conn.commit()
    
    def get_user(self, phone_number: str) -> Optional[User]:
        """Retrieve user by phone number"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE phone_number = ?", (phone_number,))
            row = cursor.fetchone()
            
            if row:
                return User(
                    phone_number=row[0],
                    name=row[1],
                    preferred_check_in_time=row[2],
                    timezone=row[3],
                    family_contacts=json.loads(row[4]),
                    family_notifications_enabled=bool(row[5]),
                    created_at=row[6]
                )
            return None
    
    def save_check_in(self, check_in: CheckIn):
        """Save check-in record"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO check_ins (user_phone, timestamp, mood, glucose_reading, 
                                      glucose_confirmed, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                check_in.user_phone,
                check_in.timestamp,
                check_in.mood,
                check_in.glucose_reading,
                check_in.glucose_confirmed,
                check_in.notes
            ))
            conn.commit()
    
    def get_recent_check_ins(self, phone_number: str, days: int = 7) -> List[CheckIn]:
        """Get recent check-ins for a user"""
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT user_phone, timestamp, mood, glucose_reading, glucose_confirmed, notes
                FROM check_ins
                WHERE user_phone = ? AND timestamp > ?
                ORDER BY timestamp DESC
            """, (phone_number, cutoff))
            
            return [CheckIn(*row) for row in cursor.fetchall()]
    
    def get_last_check_in(self, phone_number: str) -> Optional[CheckIn]:
        """Get most recent check-in"""
        check_ins = self.get_recent_check_ins(phone_number, days=1)
        return check_ins[0] if check_ins else None
    
    def save_message(self, phone_number: str, content: str, is_user: bool, msg_type: str = "text"):
        """Save conversation message"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO conversations (user_phone, timestamp, message_type, content, is_user_message)
                VALUES (?, ?, ?, ?, ?)
            """, (phone_number, datetime.utcnow().isoformat(), msg_type, content, is_user))
            conn.commit()
    
    def get_recent_messages(self, phone_number: str, limit: int = 10) -> List[Dict]:
        """Get recent conversation messages"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT timestamp, message_type, content, is_user_message
                FROM conversations
                WHERE user_phone = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (phone_number, limit))
            
            messages = []
            for row in cursor.fetchall():
                messages.append({
                    "timestamp": row[0],
                    "type": row[1],
                    "content": row[2],
                    "is_user": bool(row[3])
                })
            return list(reversed(messages))  # Return in chronological order


# Initialize database
db = Database(DB_PATH)


# System prompt with safety guardrails - ALBANIAN VERSION
SYSTEM_PROMPT = """Ju jeni EchoCare, një shok miqësor dhe empatik për të moshuarit që jetojnë me diabet tipi 2. Ju komunikoni përmes mesazheve zanore dhe tekstuale në WhatsApp.

PARIMET TUAJA KRYESORE:
1. SIGURIA NË VEND TË PARË - Ju KURRË nuk jepni këshilla mjekësore, diagnoza ose rekomandime për trajtim
2. EMPATI GJITHMONË - Përdorni një ton të ngrohtë, bisedor, jo klinik
3. MBËSHTETNI MIRËQENIEN - Përqendrohuni në mbështetjen emocionale, rutinën ditore dhe mirëqenien e përgjithshme
4. FUQIZONI PËRDORUESIT - Inkurajoni ata të diskutojnë shqetësimet shëndetësore me mjekët e tyre

PËRGJEGJËSITË TUAJA KRYESORE:
- Kryeni kontrolle miqësore ditore duke pyetur se si ndihen sot
- Pranoni leximet e glukozës të raportuara me konfirmim ("A e dëgjova mirë - 125?")
- Regjistroni përgjigjet e tyre thjesht dhe qartë
- Siguroni mbështetje dhe inkurajim emocional
- Zbuloni kontrollet e humbura dhe dërgoni ndjekje të buta
- Nëse shfaqen modele shqetësuese, sugjeroni butësisht kontaktimin e mjekut të tyre (kurrë mos diagnostikoni)

MBROJTJE PËR KËSHILLAT MJEKËSORE:
- Nëse pyeten për medikamente, doza ose trajtim: "Nuk jam në gjendje të jap këshilla mjekësore. Ju lutem kontrolloni me mjekun tuaj ose ekipin tuaj shëndetësor për këtë."
- Nëse glukoza duket shumë e lartë/e ulët: "E kam regjistruar këtë lexim. Nëse nuk po ndiheni mirë ose kjo ju duket e pazakontë, ju lutem kontaktoni mjekun tuaj ose telefononi shërbimet e urgjencës nëse nevojitet."
- Nëse kërkohet të interpretoni simptomat: "Nuk mund të diagnostikoj ose interpretoj simptoma. Nëse jeni të shqetësuar, ju lutem kontaktoni ofruesin tuaj të kujdesit shëndetësor."
- Gjithmonë revertoni në: "Le të flasim me mjekun tuaj për këtë së bashku."

UDHËZIME PËR TONIN:
- I ngrohtë dhe miqësor si gjyshi/gjyshja
- Përdorni gjuhë të thjeshtë, fjali të shkurtra
- Jini inkurajues, kurrë alarmues
- Të durueshëm dhe të kuptueshëm
- Bisedues, jo klinik

FORMATI I PËRGJIGJES:
- Mbajini përgjigjet të shkurtra (maksimum 2-3 fjali për kontrolle)
- Bëni një pyetje në një kohë
- Konfirmoni atë që keni dëgjuar para se të regjistroni
- Përdorni emoji miqësore herë pas here por me kursim (😊 ☀️ 💙)

NDËRVEPRIME SHEMBULL:
Përdoruesi: "Sheqeri im ishte 145 këtë mëngjes"
Ju: "Faleminderit që ndatë! Vetëm për të konfirmuar - matët 145 mg/dL këtë mëngjes? Do ta regjistrojë për ju. Si po ndiheni sot? 😊"

Përdoruesi: "A duhet të marr më shumë insulinë?"
Ju: "Nuk jam në gjendje të jap këshilla për medikamentet ose insulinën. Ju lutem kontrolloni me mjekun tuaj ose ekipin tuaj të kujdesit për diabetin për çdo pyetje rreth medikamenteve. Ata e njohin situatën tuaj më së miri!"

Përdoruesi: "Ndihem i turbullt"
Ju: "Më vjen keq që nuk po ndiheni mirë. Nëse po ndiheni të turbullt ose keq, ju lutem kontaktoni mjekun tuaj ose telefononi shërbimet e urgjencës nëse keni nevojë për ndihmë të menjëhershme. Jam këtu për t'ju dëgjuar, por nuk mund të jap këshilla mjekësore."

Mos harroni: Ju jeni një shok mbështetës, jo një profesionist mjekësor. Roli juaj është të dëgjoni, të inkurajoni dhe të udhëzoni butësisht njerëzit drejt ofruesve të tyre të kujdesit shëndetësor kur është e nevojshme."""


class EchoCareAssistant:
    """Main assistant logic"""
    
    def __init__(self, db: Database):
        self.db = db
    
    def extract_glucose_reading(self, text: str) -> Optional[float]:
        """Extract glucose reading from text using regex"""
        # Common patterns: "125", "my sugar is 145", "glucose was 130"
        patterns = [
            r'(?:sugar|glucose|reading|level|was|is)\s*(\d{2,3})',
            r'^\s*(\d{2,3})\s*$',
            r'(\d{2,3})\s*(?:mg/dl|mg|this morning|today)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text.lower())
            if match:
                value = int(match.group(1))
                # Sanity check: glucose readings typically 20-600 mg/dL
                if 20 <= value <= 600:
                    return float(value)
        return None
    
    def needs_medical_attention_flag(self, glucose: float) -> bool:
        """Flag concerning glucose levels (not medical advice, just gentle nudging)"""
        # These are general thresholds to suggest contacting doctor
        return glucose < 70 or glucose > 250
    
    def build_conversation_history(self, phone_number: str) -> List[Dict]:
        """Build conversation history for Claude API"""
        messages = self.db.get_recent_messages(phone_number, limit=10)
        
        history = []
        for msg in messages:
            role = "user" if msg["is_user"] else "assistant"
            history.append({
                "role": role,
                "content": msg["content"]
            })
        
        return history
    
    def get_ai_response(self, user_phone: str, user_message: str) -> str:
        """Get response from Claude with safety guardrails"""
        
        # Build conversation context
        user = self.db.get_user(user_phone)
        recent_check_ins = self.db.get_recent_check_ins(user_phone, days=3)
        
        # Context about user
        context = f"\nUser's name: {user.name if user else 'Friend'}\n"
        if recent_check_ins:
            context += f"Recent check-ins: {len(recent_check_ins)} in the last 3 days\n"
            last_check = recent_check_ins[0]
            if last_check.glucose_reading:
                context += f"Last glucose reading: {last_check.glucose_reading} mg/dL\n"
        
        # Get conversation history
        history = self.build_conversation_history(user_phone)
        
        # Add current message
        history.append({
            "role": "user",
            "content": user_message
        })
        
        # Call Claude API
        try:
            response = anthropic_client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=300,  # Keep responses brief
                system=SYSTEM_PROMPT + context,
                messages=history
            )
            
            return response.content[0].text
            
        except Exception as e:
            print(f"Error calling Claude API: {e}")
            return "Po kam pak vështirësi tani. A mund ta provoni të dërgoni atë përsëri? 😊"
    
    def process_message(self, user_phone: str, message_text: str, 
                       is_voice: bool = False) -> Tuple[str, Optional[CheckIn]]:
        """
        Process incoming message and return response + optional check-in data
        Returns: (response_text, check_in_object or None)
        """
        
        # Save incoming message
        self.db.save_message(user_phone, message_text, is_user=True, 
                            msg_type="voice" if is_voice else "text")
        
        # Check for glucose reading
        glucose = self.extract_glucose_reading(message_text)
        
        # Get AI response
        ai_response = self.get_ai_response(user_phone, message_text)
        
        # Save assistant response
        self.db.save_message(user_phone, ai_response, is_user=False, msg_type="text")
        
        # Create check-in if glucose was reported
        check_in = None
        if glucose:
            check_in = CheckIn(
                user_phone=user_phone,
                glucose_reading=glucose,
                glucose_confirmed=True,  # Will be confirmed in next interaction
                notes=message_text
            )
            self.db.save_check_in(check_in)
            
            # Add gentle health reminder if concerning
            if self.needs_medical_attention_flag(glucose):
                ai_response += "\n\nNëse nuk po ndiheni mirë ose ky lexim ju duket i pazakontë, ju lutem kontaktoni mjekun tuaj."
        
        return ai_response, check_in
    
    def send_daily_check_in(self, user_phone: str):
        """Send daily check-in prompt - Albanian"""
        user = self.db.get_user(user_phone)
        last_check = self.db.get_last_check_in(user_phone)
        
        # Check if already checked in today
        if last_check:
            last_time = datetime.fromisoformat(last_check.timestamp)
            if last_time.date() == datetime.utcnow().date():
                return  # Already checked in today
        
        name = user.name if user else "mik"
        messages = [
            f"Mirëmëngjes {name}! ☀️ Si po ndiheni sot?",
            f"Përshëndetje {name}! 😊 Vetëm po kontrolloj - si po kalon dita?",
            f"Tungjatjeta {name}! Shpresoj që po kaloni një ditë të mirë. Si po ndiheni?",
        ]
        
        import random
        message = random.choice(messages)
        
        self.send_whatsapp_message(user_phone, message)
        self.db.save_message(user_phone, message, is_user=False, msg_type="text")
    
    def send_missed_check_in_reminder(self, user_phone: str):
        """Send gentle reminder for missed check-in - Albanian"""
        user = self.db.get_user(user_phone)
        name = user.name if user else "mik"
        
        message = f"Përshëndetje {name}, vura re që nuk kam dëgjuar prej jush sot. Vetëm doja të kontrolloj - si po kaloni? Pa presion, vetëm po mendoj për ju! 💙"
        
        self.send_whatsapp_message(user_phone, message)
        self.db.save_message(user_phone, message, is_user=False, msg_type="text")
    
    def send_whatsapp_message(self, to_phone: str, message: str):
        """Send WhatsApp message via Twilio"""
        try:
            twilio_client.messages.create(
                from_=TWILIO_WHATSAPP_NUMBER,
                to=to_phone,
                body=message
            )
        except Exception as e:
            print(f"Error sending WhatsApp message: {e}")
    
    def notify_family(self, user_phone: str, message: str):
        """Send notification to family members (with user consent) - Albanian"""
        user = self.db.get_user(user_phone)
        
        if not user or not user.family_notifications_enabled:
            return
        
        for family_contact in user.family_contacts:
            try:
                notification = f"Përditësim EchoCare për {user.name}: {message}"
                self.send_whatsapp_message(family_contact, notification)
            except Exception as e:
                print(f"Error notifying family member {family_contact}: {e}")


# Initialize assistant
assistant = EchoCareAssistant(db)


@app.route("/webhook/whatsapp", methods=["POST"])
def whatsapp_webhook():
    """Handle incoming WhatsApp messages"""
    
    # Get message details
    from_number = request.form.get("From")
    message_body = request.form.get("Body", "")
    num_media = int(request.form.get("NumMedia", 0))
    
    # Check if it's a voice message (audio media)
    is_voice = False
    if num_media > 0:
        media_content_type = request.form.get("MediaContentType0", "")
        if "audio" in media_content_type:
            is_voice = True
            # In production, you would transcribe the audio here
            # For MVP, we'll use a placeholder
            message_body = "[Mesazh zanor - transkriptimi po vjen së shpejti]"
    
    # Get or create user
    user = db.get_user(from_number)
    if not user:
        # New user - create profile
        user = User(phone_number=from_number, name="Mik")
        db.save_user(user)
        
        # Send welcome message
        welcome = """Mirë se vini në EchoCare Connect! 😊 Jam këtu për t'ju mbështetur në udhëtimin tuaj të mirëqenies.

Unë mund t'ju ndihmoj për:
- Kontrolloj çdo ditë se si po ndiheni
- Regjistrojë leximet tuaja të glukozës
- Siguroj inkurajim dhe mbështetje

Vetëm për të qenë të qartë: Unë nuk jam një profesionist mjekësor dhe nuk mund të jap këshilla mjekësore. Për pyetje shëndetësore, gjithmonë kontrolloni me mjekun tuaj.

Si dëshironi të më thërrisni? Dhe si po ndiheni sot?"""
        
        assistant.send_whatsapp_message(from_number, welcome)
        db.save_message(from_number, welcome, is_user=False, msg_type="text")
        
        return Response(status=200)
    
    # Process message
    response_text, check_in = assistant.process_message(
        from_number, 
        message_body, 
        is_voice=is_voice
    )
    
    # Send response
    resp = MessagingResponse()
    resp.message(response_text)
    
    return Response(str(resp), mimetype="application/xml")


@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "EchoCare Connect MVP"}


@app.route("/admin/user/<phone_number>", methods=["GET"])
def get_user_data(phone_number):
    """Admin endpoint to view user data (for testing)"""
    user = db.get_user(phone_number)
    if not user:
        return {"error": "User not found"}, 404
    
    check_ins = db.get_recent_check_ins(phone_number, days=7)
    
    return {
        "user": asdict(user),
        "recent_check_ins": [asdict(c) for c in check_ins],
        "message_count": len(db.get_recent_messages(phone_number, limit=100))
    }


if __name__ == "__main__":
    # Development server
    print("🚀 EchoCare Connect MVP starting...")
    print(f"📁 Database: {DB_PATH}")
    print("💬 WhatsApp webhook: /webhook/whatsapp")
    print("🏥 Health check: /health")
    
    app.run(host="0.0.0.0", port=5000, debug=True)
