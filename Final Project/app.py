from flask import Flask, render_template
from pos_routes import pos_bp
from admin_routes import admin_bp


app = Flask(__name__)
app.secret_key = "dev-secret"  # needed for flash/session

@app.get("/")
def home():
    return render_template("home.html")

app.register_blueprint(pos_bp, url_prefix="/pos")
app.register_blueprint(admin_bp, url_prefix="/admin")

if __name__ == "__main__":
    app.run(debug=True)
