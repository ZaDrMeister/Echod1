# EchoCare Connect MVP - Deployment Guide

## 🎯 Overview

EchoCare Connect is a WhatsApp-based AI wellbeing assistant for older adults with type 2 diabetes. This MVP is designed for rapid deployment and pilot testing.

## ✨ Features

- ✅ WhatsApp-based interface (no app download required)
- ✅ Voice message support (with transcription)
- ✅ Daily check-in prompts
- ✅ Glucose reading logging with confirmation
- ✅ Missed check-in detection and gentle follow-ups
- ✅ Family notifications (with user consent)
- ✅ Empathetic, non-clinical conversation
- ✅ Built-in medical advice guardrails

## 🚀 Quick Start

### Prerequisites

1. **Python 3.9+** installed
2. **Anthropic API key** ([get one here](https://console.anthropic.com/))
3. **Twilio account** with WhatsApp enabled ([setup guide](https://www.twilio.com/docs/whatsapp/quickstart))
4. **ngrok** or similar for local testing (optional for production)

### Installation

```bash
# 1. Clone or download the project files
cd echocare-connect

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.template .env
# Edit .env with your actual credentials
```

### Configuration

Edit `.env` file with your credentials:

```bash
# Anthropic API Key
ANTHROPIC_API_KEY=sk-ant-xxxxx

# Twilio Credentials
TWILIO_ACCOUNT_SID=ACxxxxx
TWILIO_AUTH_TOKEN=xxxxx
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886
```

### Running Locally

**Terminal 1 - Start the Flask app:**
```bash
python echocare_app.py
```

**Terminal 2 - Start the scheduler (optional for testing):**
```bash
python scheduler.py
```

**Terminal 3 - Expose to internet (for WhatsApp webhook):**
```bash
ngrok http 5000
```

### Twilio WhatsApp Setup

1. Go to [Twilio Console](https://console.twilio.com/)
2. Navigate to Messaging → Try it out → Send a WhatsApp message
3. Configure webhook URL: `https://your-ngrok-url.ngrok.io/webhook/whatsapp`
4. Set HTTP method to POST
5. Save configuration

### Testing

Send a WhatsApp message to your Twilio WhatsApp number:
```
whatsapp:+14155238886
```

Test messages:
- "Hello" (initial greeting)
- "My glucose was 125 this morning" (glucose logging)
- "How do I feel? Pretty good today" (check-in)
- "Should I take more insulin?" (medical advice test - should refuse)

## 📁 Project Structure

```
echocare-connect/
├── echocare_app.py          # Main Flask application
├── scheduler.py             # Background tasks (check-ins, reminders)
├── requirements.txt         # Python dependencies
├── .env.template           # Environment variables template
├── echocare_data.db        # SQLite database (created automatically)
├── DEPLOYMENT.md           # This file
└── README.md               # User guide
```

## 🗄️ Database Schema

The app uses SQLite with three tables:

**users**
- phone_number (primary key)
- name
- preferred_check_in_time
- timezone
- family_contacts (JSON array)
- family_notifications_enabled
- created_at

**check_ins**
- id (auto-increment)
- user_phone
- timestamp
- mood
- glucose_reading
- glucose_confirmed
- notes

**conversations**
- id (auto-increment)
- user_phone
- timestamp
- message_type (text/voice)
- content
- is_user_message

## 🔒 Safety Features

### Medical Advice Guardrails

The system is designed with multiple layers to prevent medical advice:

1. **System prompt** explicitly prohibits medical advice
2. **Keyword detection** for medication, dosage, diagnosis questions
3. **Automatic referral** to healthcare providers
4. **Gentle language** when flagging concerning readings
5. **No interpretation** of symptoms or test results

### Example Safety Responses

| User Input | System Response |
|------------|----------------|
| "Should I take more insulin?" | "I'm not able to give advice about medication or insulin. Please check with your doctor..." |
| "What does 250 glucose mean?" | "I've logged that reading. If this seems unusual or you're feeling unwell, please contact your doctor." |
| "I feel dizzy and nauseous" | "I'm sorry you're not feeling well. If you're feeling dizzy or unwell, please contact your doctor or call emergency services..." |

## 📊 Monitoring & Admin

### Health Check
```bash
curl http://localhost:5000/health
```

### View User Data
```bash
curl http://localhost:5000/admin/user/whatsapp:+1234567890
```

### Database Queries
```bash
sqlite3 echocare_data.db

# View all users
SELECT * FROM users;

# View recent check-ins
SELECT * FROM check_ins ORDER BY timestamp DESC LIMIT 10;

# View conversation history
SELECT * FROM conversations ORDER BY timestamp DESC LIMIT 20;
```

## 🚀 Production Deployment

### Option 1: Heroku (Recommended for MVP)

```bash
# 1. Install Heroku CLI
# 2. Create Heroku app
heroku create echocare-connect

# 3. Add Procfile
echo "web: gunicorn echocare_app:app" > Procfile
echo "worker: python scheduler.py" >> Procfile

# 4. Add gunicorn to requirements.txt
echo "gunicorn==21.2.0" >> requirements.txt

# 5. Set environment variables
heroku config:set ANTHROPIC_API_KEY=your_key
heroku config:set TWILIO_ACCOUNT_SID=your_sid
heroku config:set TWILIO_AUTH_TOKEN=your_token

# 6. Deploy
git init
git add .
git commit -m "Initial commit"
git push heroku main

# 7. Scale dynos
heroku ps:scale web=1 worker=1
```

### Option 2: Railway.app

1. Connect your GitHub repo to Railway
2. Add environment variables in Railway dashboard
3. Railway will auto-detect Python and deploy

### Option 3: Google Cloud Run

```bash
# 1. Create Dockerfile
cat > Dockerfile << 'EOF'
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8080
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 echocare_app:app
EOF

# 2. Build and deploy
gcloud builds submit --tag gcr.io/YOUR_PROJECT/echocare
gcloud run deploy echocare --image gcr.io/YOUR_PROJECT/echocare --platform managed
```

## 📱 WhatsApp Setup for Production

1. **Get approved for WhatsApp Business API** (Twilio handles this)
2. **Configure your webhook** with production URL
3. **Set up phone number** (can take 1-2 weeks for approval)
4. **Test thoroughly** before giving to pilot users

## 🧪 Pilot Testing Recommendations

### Pilot Group Size
- Start with **5-10 users**
- Mix of tech comfort levels
- Must have caregiver/family member involved

### Testing Timeline
- **Week 1-2**: Onboarding, daily check-ins
- **Week 3-4**: Full feature testing
- **Week 5-6**: Feedback collection, iteration

### Key Metrics to Track
- Daily active users (DAU)
- Check-in completion rate
- Message response time
- Glucose logging frequency
- User satisfaction (NPS)
- Safety incidents (medical advice requests)

### Feedback Collection
```python
# Add to echocare_app.py for weekly feedback
@app.route("/feedback/weekly", methods=["POST"])
def send_weekly_feedback():
    """Send weekly feedback survey via WhatsApp"""
    users = db.get_all_users()
    for user in users:
        message = f"""Hi {user.name}! Quick check-in on how EchoCare is working for you:

1. How helpful has EchoCare been? (1-10)
2. What do you like most?
3. What could be better?

Reply with your thoughts anytime this week! 😊"""
        assistant.send_whatsapp_message(user.phone_number, message)
```

## 🔧 Troubleshooting

### Common Issues

**Issue: WhatsApp messages not receiving**
- Check Twilio webhook URL is correct
- Verify ngrok is running (for local testing)
- Check Twilio debugger for errors

**Issue: Voice messages not working**
- Voice transcription requires additional Twilio setup
- For MVP, voice messages show "[Voice message]" placeholder
- Full transcription requires Twilio Speech-to-Text

**Issue: Database locked errors**
- SQLite doesn't handle high concurrency well
- For production, migrate to PostgreSQL:
  ```bash
  # Add to requirements.txt
  psycopg2-binary==2.9.9
  
  # Update DATABASE_URL in .env
  DATABASE_URL=postgresql://user:pass@host/dbname
  ```

**Issue: Scheduler not running**
- Make sure both `echocare_app.py` AND `scheduler.py` are running
- Check scheduler logs for errors
- Verify schedule module is installed

## 📋 Pre-Launch Checklist

- [ ] Anthropic API key configured and tested
- [ ] Twilio WhatsApp sandbox tested successfully
- [ ] Database initialized and accessible
- [ ] Medical advice guardrails tested thoroughly
- [ ] Scheduler running and sending check-ins
- [ ] Emergency contact procedures documented
- [ ] Privacy policy created and shared with users
- [ ] User consent forms collected
- [ ] Caregiver onboarding materials prepared
- [ ] Support phone number/email published

## 🆘 Support & Emergency Procedures

### If a User Reports Emergency
The system is NOT designed for emergencies. Always direct to:
- 911 (US) or local emergency services
- User's primary care physician
- Diabetes care team

### Support Contact
Create a dedicated email/phone for support:
```
Support: support@echocare.example.com
Phone: +1-XXX-XXX-XXXX
Hours: 9am-5pm EST, Mon-Fri
```

## 📜 Legal & Compliance

### HIPAA Compliance (If in US)
- This MVP is **NOT HIPAA compliant** as-is
- For HIPAA compliance, you need:
  - Business Associate Agreement (BAA) with Twilio
  - Anthropic BAA (available on Enterprise plans)
  - Encrypted database
  - Audit logging
  - Access controls

### Terms of Service
Include clear disclaimers:
- "EchoCare is a wellbeing companion, not a medical device"
- "Never use EchoCare for medical emergencies"
- "Always consult your healthcare provider for medical advice"

### Privacy Policy
- Data storage location
- Data retention policy (recommend 90 days)
- User data deletion procedures
- Third-party data sharing (Twilio, Anthropic)

## 🔄 Iteration & Updates

### Adding Features
The MVP is designed for easy extension:

**Add medication reminders:**
```python
# In scheduler.py
def send_medication_reminders():
    # Check user.medication_schedule
    # Send reminder at specified times
    pass

schedule.every().hour.do(send_medication_reminders)
```

**Add meal logging:**
```python
# In echocare_app.py
def extract_meal_info(text):
    # Parse meal type and time
    # Log to database
    pass
```

**Add weekly summaries:**
```python
# In scheduler.py
def send_weekly_summary():
    check_ins = db.get_recent_check_ins(phone, days=7)
    # Generate summary with Claude
    # Send via WhatsApp
    pass

schedule.every().monday.at("09:00").do(send_weekly_summary)
```

## 📞 Getting Help

- **Anthropic Claude API**: https://docs.anthropic.com/
- **Twilio WhatsApp**: https://www.twilio.com/docs/whatsapp
- **Flask Documentation**: https://flask.palletsprojects.com/

## 🎉 Next Steps After Pilot

1. Collect and analyze pilot feedback
2. Iterate on conversation flows
3. Add requested features (meal logging, exercise tracking)
4. Scale to larger user group (50-100)
5. Explore HIPAA compliance path
6. Consider custom WhatsApp Business number
7. Build admin dashboard for caregivers
8. Integrate with health data APIs (Apple Health, Fitbit)

---

**Questions?** The code is thoroughly commented - check `echocare_app.py` for implementation details.

**Ready to launch!** 🚀
