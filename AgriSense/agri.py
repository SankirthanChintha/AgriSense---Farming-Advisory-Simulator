from flask import Flask, render_template, request, redirect, url_for, flash
from flask_mysqldb import MySQL
import MySQLdb.cursors
import os

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "change-this-secret")

# MySQL configuration - replace with real credentials or environment variables
app.config['MYSQL_HOST'] = os.environ.get('MYSQL_HOST', 'localhost')
app.config['MYSQL_USER'] = os.environ.get('MYSQL_USER', 'root')
app.config['MYSQL_PASSWORD'] = os.environ.get('MYSQL_PASSWORD', 'bunny123')
app.config['MYSQL_DB'] = os.environ.get('MYSQL_DB', 'agri')

mysql = MySQL(app)

# Utility: classify weather from numeric inputs
def classify_weather(temperature_c, rainfall_mm):
    """
    Return one of: 'cool', 'normal', 'warm', 'rainy'
    Rules (adjustable):
      - rainy: rainfall_mm >= 5
      - cool: temperature_c < 18
      - warm: temperature_c > 28
      - normal: otherwise
    """
    if rainfall_mm >= 5:
        return "rainy"
    if temperature_c < 18:
        return "cool"
    if temperature_c > 28:
        return "warm"
    return "normal"

@app.route('/')
def index():
    return render_template('index.html')

# CROPS - Growth range in months: stored as min_month and max_month
@app.route('/crops')
def crops():
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT * FROM crops ORDER BY name")
    crops = cur.fetchall()
    cur.close()
    return render_template('crops.html', crops=crops)

@app.route('/crops/add', methods=['GET', 'POST'])
def add_crop():
    if request.method == 'POST':
        name = request.form.get('name').strip()
        min_month = int(request.form.get('min_month') or 0)
        max_month = int(request.form.get('max_month') or 0)
        water_level_unit = request.form.get('water_unit')  # 'liters' or 'tons'
        water_amount = float(request.form.get('water_amount') or 0.0)
        soil_moisture = request.form.get('soil_moisture')  # 'wet','normal','dry'
        soiltype = request.form.get('soiltype')

        # Basic validation
        if not name or min_month <= 0 or max_month <= 0 or min_month > max_month:
            flash("Provide valid name and growth month range (min <= max, both > 0).", "danger")
            return redirect(url_for('add_crop'))

        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO crops (name, min_growth_month, max_growth_month, water_amount, water_unit, soil_moisture, soiltype) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (name, min_month, max_month, water_amount, water_level_unit, soil_moisture, soiltype)
        )
        mysql.connection.commit()
        cur.close()
        flash("Crop added.", "success")
        return redirect(url_for('crops'))
    return render_template('add_crop.html')

@app.route('/crops/delete/<int:crop_id>', methods=['POST'])
def delete_crop(crop_id):
    cur = mysql.connection.cursor()
    cur.execute("DELETE FROM crops WHERE id = %s", (crop_id,))
    mysql.connection.commit()
    cur.close()
    flash("Crop deleted.", "info")
    return redirect(url_for('crops'))

# SOIL - store moisture level (wet/normal/dry) and optional water level units
@app.route('/soil')
def soil():
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT * FROM soil ORDER BY location")
    soils = cur.fetchall()
    cur.close()
    return render_template('soil.html', soils=soils)

@app.route('/soil/add', methods=['GET', 'POST'])
def add_soil():
    if request.method == 'POST':
        location = request.form.get('location').strip()
        moisture = request.form.get('moisture')  # wet/normal/dry
        water_amount = float(request.form.get('water_amount') or 0.0)
        water_unit = request.form.get('water_unit')  # liters/tons
        ph = float(request.form.get('pH') or 0.0)
        nitrogen = float(request.form.get('nitrogen') or 0.0)
        phosphorus = float(request.form.get('phosphorus') or 0.0)
        potassium = float(request.form.get('potassium') or 0.0)

        if not location:
            flash("Provide soil location.", "danger")
            return redirect(url_for('add_soil'))

        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO soil (location, moisture_level, water_amount, water_unit, pH, nitrogen, phosphorus, potassium)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (location, moisture, water_amount, water_unit, ph, nitrogen, phosphorus, potassium)
        )
        mysql.connection.commit()
        cur.close()
        flash("Soil record added.", "success")
        return redirect(url_for('soil'))
    return render_template('add_soil.html')

# WEATHER - store numeric values and computed classification
@app.route('/weather')
def weather():
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT * FROM weather ORDER BY date DESC")
    weather = cur.fetchall()
    cur.close()
    return render_template('weather.html', weather=weather)

@app.route('/weather/add', methods=['GET', 'POST'])
def add_weather():
    if request.method == 'POST':
        date = request.form.get('date')
        temperature = float(request.form.get('temperature') or 0.0)
        rainfall = float(request.form.get('rainfall') or 0.0)
        humidity = float(request.form.get('humidity') or 0.0)

        classification = classify_weather(temperature, rainfall)

        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO weather (date, temperature, rainfall, humidity, classification) VALUES (%s,%s,%s,%s,%s)",
            (date, temperature, rainfall, humidity, classification)
        )
        mysql.connection.commit()
        cur.close()
        flash(f"Weather added and classified as '{classification}'.", "success")
        return redirect(url_for('weather'))
    return render_template('add_weather.html')

# ADVISORY - improved logic using ranges and qualitative fields
@app.route('/advisory')
def advisory():
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT * FROM crops")
    crops = cur.fetchall()
    cur.execute("SELECT * FROM soil")
    soils = cur.fetchall()
    cur.execute("SELECT * FROM weather ORDER BY date DESC LIMIT 1")
    recent_weather = cur.fetchone()
    cur.close()

    advice = []
    for c in crops:
        msg = f"Crop {c['name']} (growth {c['min_growth_month']}-{c['max_growth_month']} months): "
        # Soil moisture check: prefer normal or wet
        soil_ok = any(s['moisture_level'] in ('normal','wet') for s in soils)
        if soil_ok:
            msg += "Soil moisture OK; "
        else:
            msg += "Soil is dry; irrigation recommended; "

        # Water amount check - normalize units: assume stored either 'liters' or 'tons' (1 ton water ~ 1000 liters)
        required = c.get('water_amount') or 0.0
        unit = c.get('water_unit') or 'liters'
        # pick an example soil record to compare if exists
        if soils:
            s = soils[0]
            available = s.get('water_amount') or 0.0
            avail_unit = s.get('water_unit') or 'liters'
            # convert both to liters for comparison
            def to_liters(amount, u):
                if u == 'tons':
                    return amount * 1000.0
                return amount
            if to_liters(available, avail_unit) < to_liters(required, unit):
                msg += "Available water < crop requirement; irrigate. "
            else:
                msg += "Water level sufficient. "

        # Weather-based advice
        if recent_weather:
            cls = recent_weather.get('classification')
            msg += f"Recent weather: {cls}. "
            if cls == 'rainy':
                msg += "Reduce irrigation; watch for waterlogging. "
            elif cls == 'cool':
                msg += "Growing may slow; consider frost protection if needed. "
            elif cls == 'warm':
                msg += "Heat stress risk; increase watering and shading if needed. "
            else:
                msg += "Conditions normal. "
        else:
            msg += "No recent weather data. "

        advice.append(msg)

    return render_template('advisory.html', advice=advice)

if __name__ == '__main__':
    app.run(debug=True)
