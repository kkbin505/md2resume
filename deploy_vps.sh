#!/bin/bash

# VPS Deployment Script - md2resume Job Recommendation Bot

set -e  # Exit immediately if a command exits with a non-zero status

PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
VENV_DIR="$PROJECT_DIR/venv_job"
SERVICE_NAME="md2resume-job-bot"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

echo "📦 md2resume Job Recommendation Bot - VPS Deployment"
echo "================================================"
echo "Project Directory: $PROJECT_DIR"
echo ""

# 1. Check Python Environment
echo "✅ Checking Python environment..."
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 is not installed"
    exit 1
fi
python3 --version

# 2. Create Virtual Environment
if [ ! -d "$VENV_DIR" ]; then
    echo "✅ Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
else
    echo "✅ Virtual environment already exists"
fi

# 3. Activate Virtual Environment and Install Dependencies
echo "✅ Installing dependencies..."
source "$VENV_DIR/bin/activate"
pip install --upgrade pip
pip install -r "$PROJECT_DIR/requirements.txt"

# 4. Check .env file
if [ ! -f "$PROJECT_DIR/.env" ]; then
    echo "⚠️  .env file not found. Please create it from .env.example:"
    echo "   cp $PROJECT_DIR/.env.example $PROJECT_DIR/.env"
    echo "   Then edit .env and add your Telegram Token and User IDs"
    exit 1
else
    echo "✅ .env file exists"
fi

# 5. Create systemd service file
echo "✅ Creating systemd service..."
sudo tee "$SERVICE_FILE" > /dev/null <<EOF
[Unit]
Description=md2resume Job Recommendation Telegram Bot
After=network.target

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=$PROJECT_DIR
ExecStart=$VENV_DIR/bin/python $PROJECT_DIR/job_telegram_bot.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

# 6. Enable and Start Service
echo "✅ Enabling system service..."
sudo systemctl daemon-reload
sudo systemctl enable "$SERVICE_NAME"

echo ""
echo "================================================"
echo "✨ Deployment Complete!"
echo ""
echo "Next steps:"
echo "  1. Edit your .env file with your configurations:"
echo "     nano $PROJECT_DIR/.env"
echo ""
echo "  2. Start the service:"
echo "     sudo systemctl start $SERVICE_NAME"
echo ""
echo "  3. Check service status:"
echo "     sudo systemctl status $SERVICE_NAME"
echo ""
echo "  4. View live logs:"
echo "     sudo journalctl -u $SERVICE_NAME -f"
echo ""
echo "Daily recommendations will be sent to your Telegram every day at 7:00 PST"
