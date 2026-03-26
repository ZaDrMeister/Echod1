"""
Scheduler for EchoCare Connect
Handles:
- Daily check-in prompts
- Missed check-in detection
- Family notifications
"""

import schedule
import time
from datetime import datetime, timedelta
from echocare_app import db, assistant
import sqlite3


def send_daily_check_ins():
    """Send daily check-in prompts to all active users"""
    print(f"[{datetime.now()}] Running daily check-in scheduler...")
    
    with sqlite3.connect(db.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT phone_number, preferred_check_in_time FROM users")
        users = cursor.fetchall()
    
    for phone, check_in_time in users:
        try:
            # Parse preferred time (simplified - assumes UTC)
            hour, minute = map(int, check_in_time.split(':'))
            now = datetime.utcnow()
            
            # Send if within 30 minutes of preferred time
            if now.hour == hour and abs(now.minute - minute) <= 30:
                assistant.send_daily_check_in(phone)
                print(f"✅ Sent daily check-in to {phone}")
        except Exception as e:
            print(f"❌ Error sending check-in to {phone}: {e}")


def check_for_missed_check_ins():
    """Detect users who haven't checked in and send gentle reminders"""
    print(f"[{datetime.now()}] Checking for missed check-ins...")
    
    with sqlite3.connect(db.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT phone_number, name FROM users")
        users = cursor.fetchall()
    
    cutoff_time = (datetime.utcnow() - timedelta(hours=36)).isoformat()
    
    for phone, name in users:
        try:
            # Get last check-in
            last_check = db.get_last_check_in(phone)
            
            # If no check-in in 36 hours, send reminder
            if not last_check or last_check.timestamp < cutoff_time:
                # Check if we already sent a reminder today
                recent_messages = db.get_recent_messages(phone, limit=5)
                
                # Don't spam - only send one reminder per day
                reminder_sent_today = False
                for msg in recent_messages:
                    if not msg["is_user"] and "haven't heard from you" in msg["content"]:
                        msg_time = datetime.fromisoformat(msg["timestamp"])
                        if msg_time.date() == datetime.utcnow().date():
                            reminder_sent_today = True
                            break
                
                if not reminder_sent_today:
                    assistant.send_missed_check_in_reminder(phone)
                    print(f"📮 Sent missed check-in reminder to {name} ({phone})")
        
        except Exception as e:
            print(f"❌ Error checking {phone}: {e}")


def analyze_patterns_and_notify_family():
    """Analyze patterns and notify family if consent given"""
    print(f"[{datetime.now()}] Analyzing patterns for family notifications...")
    
    with sqlite3.connect(db.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT phone_number, name, family_notifications_enabled 
            FROM users 
            WHERE family_notifications_enabled = 1
        """)
        users = cursor.fetchall()
    
    for phone, name, _ in users:
        try:
            # Get recent check-ins
            check_ins = db.get_recent_check_ins(phone, days=7)
            
            if len(check_ins) < 2:
                continue
            
            # Simple pattern: 3+ consecutive high/low readings
            glucose_readings = [c.glucose_reading for c in check_ins if c.glucose_reading]
            
            if len(glucose_readings) >= 3:
                recent_three = glucose_readings[:3]
                
                if all(g > 200 for g in recent_three):
                    message = f"{name} ka pasur 3 lexime të fundit të glukozës mbi 200. Mund të dëshironi të kontrolloni me ta."
                    assistant.notify_family(phone, message)
                    print(f"👨‍👩‍👧 Notified family for {name} (high readings pattern)")
                
                elif all(g < 80 for g in recent_three):
                    message = f"{name} ka pasur 3 lexime të fundit të glukozës nën 80. Mund të dëshironi të kontrolloni me ta."
                    assistant.notify_family(phone, message)
                    print(f"👨‍👩‍👧 Notified family for {name} (low readings pattern)")
        
        except Exception as e:
            print(f"❌ Error analyzing patterns for {phone}: {e}")


def main():
    """Main scheduler loop"""
    print("🕐 EchoCare Scheduler Starting...")
    print("Scheduled tasks:")
    print("  - Daily check-ins: Every 30 minutes (checks user preferences)")
    print("  - Missed check-in detection: Every 6 hours")
    print("  - Family notifications: Every 12 hours")
    
    # Schedule tasks
    schedule.every(30).minutes.do(send_daily_check_ins)
    schedule.every(6).hours.do(check_for_missed_check_ins)
    schedule.every(12).hours.do(analyze_patterns_and_notify_family)
    
    # Run initial checks
    send_daily_check_ins()
    check_for_missed_check_ins()
    
    # Main loop
    while True:
        schedule.run_pending()
        time.sleep(60)  # Check every minute


if __name__ == "__main__":
    main()
