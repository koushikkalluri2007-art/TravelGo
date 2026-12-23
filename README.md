# TravelGo: Cloud-Based Travel Booking Platform

A full-stack Flask web application where users can register, log in, search **buses, trains, flights, and hotels**, pick **bus seats** interactively, filter hotels by **Luxury** or **Budget**, view **booking summaries**, cancel bookings, and receive **real-time email alerts**.

Supports two modes seamlessly:
- **Local Demo Mode (`USE_AWS=false`, default):** Uses a local JSON store (`data/local_store.json`) and logs simulated Amazon SNS email payloads (`data/sns_alerts.json`) viewable inside **My Bookings**.
- **AWS Production Mode (`USE_AWS=true`):** Uses **Amazon DynamoDB** (`Users`, `Bookings`), **Amazon SNS** email alerts, and an **EC2 IAM Role** (no hardcoded access keys).

---

## Run Locally

```powershell
cd C:\Users\ADMIN\.gemini\antigravity\scratch\travelgo
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

---

## Deploy to AWS (EC2 + DynamoDB + SNS + IAM)

1. **Create DynamoDB tables & SNS topic** (via AWS Console or `aws/setup_aws.sh`):
   - `Users`: Partition key `email` (String), On-demand billing
   - `Bookings`: Partition key `user_email` (String), Sort key `booking_id` (String), On-demand billing
   - SNS Standard topic: `TravelGoBookingAlerts` + confirmed email subscription
2. **Create IAM Role (`TravelGoEC2Role`)**:
   - Trusted entity: EC2
   - Attach `aws/iam-policy.json` (replace `REGION` and `ACCOUNT_ID` with yours)
3. **Launch Amazon EC2** (Ubuntu Server 22.04/24.04 LTS, `t2.micro` or `t3.micro`):
   - Security Group inbound: SSH (22) from My IP, HTTP (80) from `0.0.0.0/0`
   - Attach IAM instance profile: `TravelGoEC2Role`
4. **Configure and start on EC2**:
   ```bash
   sudo apt update && sudo apt install -y python3-pip python3-venv nginx
   cd ~/travelgo
   python3 -m venv venv && source venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env  # set USE_AWS=true, SNS_TOPIC_ARN, FLASK_SECRET_KEY
   sudo cp deploy/travelgo.service /etc/systemd/system/travelgo.service
   sudo systemctl daemon-reload && sudo systemctl enable --now travelgo
   sudo cp deploy/nginx-travelgo.conf /etc/nginx/sites-available/travelgo
   sudo ln -s /etc/nginx/sites-available/travelgo /etc/nginx/sites-enabled/travelgo
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo systemctl restart nginx
   ```
5. Visit `http://<EC2-PUBLIC-IP>` and check `/health` to verify `mode: "aws"`.

---

## Key Features

- Unified search for **Buses, Trains, Flights, and Hotels**
- Interactive **bus seat selection** (2+2 layout, live fare calc, double-booking prevention)
- **Hotel tier filtering** (`All`, `Luxury`, `Budget`) and sorting by price/rating
- Password hashing (`werkzeug.security`) and protected booking routes
- **Booking summary** ticket view + **My Bookings** history with cancellation
- Real-time confirmation and cancellation alerts via **Amazon SNS** (or local simulator)
