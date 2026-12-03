import os
import html
import pymysql
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# --- 1. MYSQL CONFIGURATION ---
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",        # Change if your MySQL has a password
    "autocommit": True
}
DB_NAME = "demo_db"
HTML_FILE = "index.html"

# --- 2. AUTOMATIC DATABASE & TABLE SETUP ---
def init_db():
    setup_conn = pymysql.connect(**DB_CONFIG) #** took separate strings for connection like host="", database ="", if not write ** then set like host={host=""}
    with setup_conn.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}") #f stands for formatted string literal
    setup_conn.close()

    conn = pymysql.connect(**DB_CONFIG, database=DB_NAME)
    with conn.cursor() as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS players (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                score INT NOT NULL
            )
        """) #for multiline string 3 time " needed"
    return conn

conn = init_db()

# --- 3. HTML TEMPLATE RENDERER ---
def render_html(context):
    base_dir = os.path.dirname(os.path.abspath(__file__))
    template_path = os.path.join(base_dir, HTML_FILE)
    with open(template_path, "r", encoding="utf-8") as file:
        content = file.read()
    for key, value in context.items():
        content = content.replace(f"{{{{{key}}}}}", str(value))
    return content

# --- 4. HTTP REQUEST HANDLER ---
class CRUDHandler(BaseHTTPRequestHandler):

    def do_GET(self):
        conn.ping(reconnect=True)
        parsed_path = urlparse(self.path)
        params = parse_qs(parsed_path.query) #localhost:8000/

        # LIVE DEMO STEP 4: DELETE OPERATION
        if parsed_path.path == "/delete" and "id" in params:
            player_id = params["id"][0]
            with conn.cursor() as cursor:
                cursor.execute("DELETE FROM players WHERE id = %s", (player_id,))
            print(f"[DELETE] Removed player ID #{player_id}")
            self.redirect("/?msg=deleted")
            return

        banners = {
            "created": "[POST -> CREATE] New Player Added to MySQL!",
            "updated": "[POST -> UPDATE] Player Score Updated in MySQL!",
            "deleted": "[GET -> DELETE] Player Eliminated from MySQL!"
        }
        msg = params.get("msg", [None])[0]
        action_banner = banners.get(msg, "[GET] Loaded Leaderboard from MySQL Database")

        edit_id = params.get("edit", [None])[0]
        edit_name, edit_score = "", ""
        if edit_id:
            with conn.cursor() as cursor:
                cursor.execute("SELECT name, score FROM players WHERE id = %s", (edit_id,))
                row = cursor.fetchone()
            if row:
                edit_name = html.escape(row[0])
                edit_score = str(row[1])
                action_banner = f"Editing Player #{edit_id}..."

        # LIVE DEMO STEP 1: READ OPERATION
        players = []
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, name, score FROM players ORDER BY score DESC")
            players = cursor.fetchall()

        rows_html = ""
        for rank, (p_id, name, score) in enumerate(players, start=1):
            safe_name = html.escape(name)
            medal = {1: "#1 (Gold)", 2: "#2 (Silver)", 3: "#3 (Bronze)"}.get(rank, f"#{rank}")
            rows_html += f"""
            <tr>
                <td class="rank">{medal}</td>
                <td><strong>{safe_name}</strong></td>
                <td><span class="badge">{score} pts</span></td>
                <td>
                    <a class="btn-edit" href="/?edit={p_id}">Edit</a>
                    <a class="btn-del" href="/delete?id={p_id}" onclick="return confirm('Kick {safe_name}?')">Delete</a>
                </td>
            </tr>
            """

        if not rows_html:
            rows_html = '<tr><td colspan="4" style="text-align:center; color:#94a3b8;">No players yet!</td></tr>'

        page_output = render_html({
            "ACTION_BANNER": action_banner,
            "FORM_ACTION": "/update" if edit_id else "/create",
            "HIDDEN_ID": f'<input type="hidden" name="id" value="{html.escape(edit_id)}">' if edit_id else "",
            "EDIT_NAME": edit_name,
            "EDIT_SCORE": edit_score,
            "BTN_TEXT": "Save Changes" if edit_id else "+ Add Player",
            "CANCEL_BTN": '<a href="/" class="btn-cancel">Cancel</a>' if edit_id else "",
            "TABLE_ROWS": rows_html
        })

        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(page_output.encode("utf-8"))

    def do_POST(self):
        conn.ping(reconnect=True)
        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length).decode("utf-8")
        params = parse_qs(post_data)

        # LIVE DEMO STEP 2: CREATE OPERATION
        if self.path == "/create":
            name = params.get("name", [""])[0].strip()
            score = int(params.get("score", [0])[0])
            if name:
                with conn.cursor() as cursor:
                    cursor.execute("INSERT INTO players (name, score) VALUES (%s, %s)", (name, score))
                print(f"[CREATE] Added {name} ({score} pts)")
            self.redirect("/?msg=created")

        # LIVE DEMO STEP 3: UPDATE OPERATION
        elif self.path == "/update":
            p_id = params.get("id", [""])[0]
            name = params.get("name", [""])[0].strip()
            score = int(params.get("score", [0])[0])
            if p_id and name:
                with conn.cursor() as cursor:
                    cursor.execute("UPDATE players SET name = %s, score = %s WHERE id = %s", (name, score, p_id))
                print(f"[UPDATE] Updated ID #{p_id} -> {name} ({score} pts)")
            self.redirect("/?msg=updated")

    def redirect(self, location):
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    def log_message(self, format, *args):
        pass

if __name__ == "__main__":
    server = HTTPServer(("localhost", 8000), CRUDHandler)
    print("Server running at http://localhost:8000 (Connected to MySQL)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        conn.close()