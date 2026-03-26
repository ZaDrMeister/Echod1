"""
Simple Admin Dashboard for EchoCare Connect
View pilot user stats and engagement metrics
"""

from flask import Flask, render_template_string, jsonify
from echocare_app import db
import sqlite3
from datetime import datetime, timedelta
from collections import defaultdict

admin_app = Flask(__name__)

# HTML template for admin dashboard
DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>EchoCare Admin Dashboard</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #f5f7fa;
            padding: 20px;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
        }
        
        header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            border-radius: 15px;
            margin-bottom: 30px;
        }
        
        h1 {
            font-size: 2em;
            margin-bottom: 10px;
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        
        .stat-card {
            background: white;
            padding: 25px;
            border-radius: 15px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        
        .stat-card h3 {
            color: #667eea;
            font-size: 0.9em;
            text-transform: uppercase;
            margin-bottom: 10px;
        }
        
        .stat-value {
            font-size: 2.5em;
            font-weight: bold;
            color: #333;
        }
        
        .stat-label {
            color: #666;
            font-size: 0.9em;
            margin-top: 5px;
        }
        
        .users-table {
            background: white;
            border-radius: 15px;
            padding: 25px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            overflow-x: auto;
        }
        
        table {
            width: 100%;
            border-collapse: collapse;
        }
        
        th {
            background: #f8f9fa;
            padding: 15px;
            text-align: left;
            font-weight: 600;
            color: #667eea;
            border-bottom: 2px solid #e9ecef;
        }
        
        td {
            padding: 15px;
            border-bottom: 1px solid #e9ecef;
        }
        
        tr:hover {
            background: #f8f9fa;
        }
        
        .badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.85em;
            font-weight: 600;
        }
        
        .badge-active {
            background: #d4edda;
            color: #155724;
        }
        
        .badge-inactive {
            background: #f8d7da;
            color: #721c24;
        }
        
        .badge-new {
            background: #d1ecf1;
            color: #0c5460;
        }
        
        .refresh-btn {
            background: #667eea;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 1em;
            float: right;
        }
        
        .refresh-btn:hover {
            background: #5568d3;
        }
        
        .chart {
            background: white;
            border-radius: 15px;
            padding: 25px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            margin-bottom: 30px;
        }
        
        .alert {
            background: #fff3cd;
            border-left: 4px solid #ffc107;
            padding: 15px 20px;
            border-radius: 8px;
            margin-bottom: 20px;
        }
        
        .alert h4 {
            color: #856404;
            margin-bottom: 5px;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>💙 EchoCare Connect Admin Dashboard</h1>
            <p>Pilot Program Monitoring</p>
            <button class="refresh-btn" onclick="location.reload()">↻ Refresh</button>
        </header>
        
        <div class="stats-grid">
            <div class="stat-card">
                <h3>Total Users</h3>
                <div class="stat-value">{{ stats.total_users }}</div>
                <div class="stat-label">Enrolled in pilot</div>
            </div>
            
            <div class="stat-card">
                <h3>Active Today</h3>
                <div class="stat-value">{{ stats.active_today }}</div>
                <div class="stat-label">{{ stats.active_today_pct }}% engagement</div>
            </div>
            
            <div class="stat-card">
                <h3>Check-Ins (7d)</h3>
                <div class="stat-value">{{ stats.checkins_7d }}</div>
                <div class="stat-label">Avg {{ stats.avg_checkins_per_user }}/user</div>
            </div>
            
            <div class="stat-card">
                <h3>Glucose Logs (7d)</h3>
                <div class="stat-value">{{ stats.glucose_logs_7d }}</div>
                <div class="stat-label">{{ stats.glucose_log_rate }}% of check-ins</div>
            </div>
        </div>
        
        {% if stats.missed_checkins > 0 %}
        <div class="alert">
            <h4>⚠️ Attention Required</h4>
            <p>{{ stats.missed_checkins }} user(s) haven't checked in for 48+ hours</p>
        </div>
        {% endif %}
        
        <div class="users-table">
            <h2 style="margin-bottom: 20px; color: #333;">Pilot Users</h2>
            <table>
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Phone</th>
                        <th>Status</th>
                        <th>Last Check-In</th>
                        <th>Check-Ins (7d)</th>
                        <th>Glucose Logs (7d)</th>
                        <th>Avg Glucose</th>
                        <th>Joined</th>
                    </tr>
                </thead>
                <tbody>
                    {% for user in users %}
                    <tr>
                        <td><strong>{{ user.name }}</strong></td>
                        <td>{{ user.phone }}</td>
                        <td>
                            {% if user.days_since_checkin == 0 %}
                            <span class="badge badge-active">Active Today</span>
                            {% elif user.days_since_checkin <= 1 %}
                            <span class="badge badge-active">Active</span>
                            {% elif user.days_since_checkin <= 3 %}
                            <span class="badge badge-new">Recent</span>
                            {% else %}
                            <span class="badge badge-inactive">Inactive</span>
                            {% endif %}
                        </td>
                        <td>{{ user.last_checkin }}</td>
                        <td>{{ user.checkins_7d }}</td>
                        <td>{{ user.glucose_logs_7d }}</td>
                        <td>{{ user.avg_glucose }}</td>
                        <td>{{ user.joined_date }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
    
    <script>
        // Auto-refresh every 5 minutes
        setTimeout(() => location.reload(), 300000);
    </script>
</body>
</html>
"""


def get_dashboard_stats():
    """Get statistics for dashboard"""
    stats = {
        'total_users': 0,
        'active_today': 0,
        'active_today_pct': 0,
        'checkins_7d': 0,
        'glucose_logs_7d': 0,
        'glucose_log_rate': 0,
        'avg_checkins_per_user': 0,
        'missed_checkins': 0,
    }
    
    with sqlite3.connect(db.db_path) as conn:
        cursor = conn.cursor()
        
        # Total users
        cursor.execute("SELECT COUNT(*) FROM users")
        stats['total_users'] = cursor.fetchone()[0]
        
        if stats['total_users'] == 0:
            return stats
        
        # Active today (checked in within 24 hours)
        cutoff_24h = (datetime.utcnow() - timedelta(hours=24)).isoformat()
        cursor.execute("""
            SELECT COUNT(DISTINCT user_phone) 
            FROM check_ins 
            WHERE timestamp > ?
        """, (cutoff_24h,))
        stats['active_today'] = cursor.fetchone()[0]
        stats['active_today_pct'] = round(stats['active_today'] / stats['total_users'] * 100)
        
        # Check-ins in last 7 days
        cutoff_7d = (datetime.utcnow() - timedelta(days=7)).isoformat()
        cursor.execute("SELECT COUNT(*) FROM check_ins WHERE timestamp > ?", (cutoff_7d,))
        stats['checkins_7d'] = cursor.fetchone()[0]
        stats['avg_checkins_per_user'] = round(stats['checkins_7d'] / stats['total_users'], 1)
        
        # Glucose logs in last 7 days
        cursor.execute("""
            SELECT COUNT(*) FROM check_ins 
            WHERE timestamp > ? AND glucose_reading IS NOT NULL
        """, (cutoff_7d,))
        stats['glucose_logs_7d'] = cursor.fetchone()[0]
        
        if stats['checkins_7d'] > 0:
            stats['glucose_log_rate'] = round(stats['glucose_logs_7d'] / stats['checkins_7d'] * 100)
        
        # Missed check-ins (48+ hours)
        cutoff_48h = (datetime.utcnow() - timedelta(hours=48)).isoformat()
        cursor.execute("""
            SELECT COUNT(*) FROM users u
            WHERE NOT EXISTS (
                SELECT 1 FROM check_ins c 
                WHERE c.user_phone = u.phone_number 
                AND c.timestamp > ?
            )
        """, (cutoff_48h,))
        stats['missed_checkins'] = cursor.fetchone()[0]
    
    return stats


def get_user_details():
    """Get detailed user information"""
    users = []
    
    with sqlite3.connect(db.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT phone_number, name, created_at FROM users")
        
        for phone, name, created_at in cursor.fetchall():
            user_data = {
                'phone': phone,
                'name': name,
                'joined_date': datetime.fromisoformat(created_at).strftime('%Y-%m-%d'),
                'checkins_7d': 0,
                'glucose_logs_7d': 0,
                'avg_glucose': 'N/A',
                'last_checkin': 'Never',
                'days_since_checkin': 999,
            }
            
            # Get check-in stats
            cutoff_7d = (datetime.utcnow() - timedelta(days=7)).isoformat()
            cursor.execute("""
                SELECT COUNT(*), 
                       SUM(CASE WHEN glucose_reading IS NOT NULL THEN 1 ELSE 0 END),
                       AVG(glucose_reading),
                       MAX(timestamp)
                FROM check_ins 
                WHERE user_phone = ? AND timestamp > ?
            """, (phone, cutoff_7d))
            
            row = cursor.fetchone()
            if row and row[0]:
                user_data['checkins_7d'] = row[0]
                user_data['glucose_logs_7d'] = row[1] or 0
                
                if row[2]:
                    user_data['avg_glucose'] = f"{row[2]:.0f} mg/dL"
                
                if row[3]:
                    last_time = datetime.fromisoformat(row[3])
                    user_data['last_checkin'] = last_time.strftime('%Y-%m-%d %H:%M')
                    days_ago = (datetime.utcnow() - last_time).days
                    user_data['days_since_checkin'] = days_ago
            
            users.append(user_data)
    
    # Sort by most recently active
    users.sort(key=lambda x: x['days_since_checkin'])
    
    return users


@admin_app.route('/')
def dashboard():
    """Render admin dashboard"""
    stats = get_dashboard_stats()
    users = get_user_details()
    
    return render_template_string(DASHBOARD_HTML, stats=stats, users=users)


@admin_app.route('/api/stats')
def api_stats():
    """API endpoint for stats"""
    return jsonify(get_dashboard_stats())


@admin_app.route('/api/users')
def api_users():
    """API endpoint for user details"""
    return jsonify(get_user_details())


if __name__ == '__main__':
    print("🎛️  Starting EchoCare Admin Dashboard...")
    print("📊 Dashboard: http://localhost:5001")
    print("📡 API Stats: http://localhost:5001/api/stats")
    print("👥 API Users: http://localhost:5001/api/users")
    
    admin_app.run(host='0.0.0.0', port=5001, debug=True)
