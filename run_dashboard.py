import os
import http.server
import socketserver
from dotenv import load_dotenv

load_dotenv()

PORT = 8501
URL = os.getenv("APPS_SCRIPT_URL", "")

# Write configuration dynamically for client-side JavaScript access
with open("config.js", "w") as f:
    f.write(f"// Generated dynamically from .env\nconst CONFIG = {{\n  APPS_SCRIPT_URL: '{URL}'\n}};\n")

class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        # Silence standard HTTP logs for a cleaner terminal output
        pass

print(f"==================================================")
print(f"🚀 Reddit Sentiment Monitor is running!")
print(f"👉 Local URL: http://localhost:{PORT}")
print(f"Press Ctrl+C to stop the server.")
print(f"==================================================")

try:
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), DashboardHandler) as httpd:
        httpd.serve_forever()
except KeyboardInterrupt:
    print("\nShutting down server. Goodbye!")
except Exception as e:
    print(f"Error starting server: {e}")
