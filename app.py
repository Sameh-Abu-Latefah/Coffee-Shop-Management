from flask import Flask, render_template

app = Flask(__name__)

@app.get("/")
def home():
    return render_template("home.html")

@app.get("/pos")
def pos_home():
    return "<h1>POS module</h1><p>Next: transactions screen</p>"

@app.get("/warehouse")
def warehouse_home():
    return "<h1>Warehouse module</h1><p>Next: inventory / transfers</p>"

@app.get("/admin")
def admin_home():
    return "<h1>Admin module</h1><p>Next: products / menu items</p>"

if __name__ == "__main__":
    app.run(debug=True)
