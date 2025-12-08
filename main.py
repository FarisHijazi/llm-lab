"""
Bulk Messaging Server - Send emails and WhatsApp messages in bulk
"""
import os
import io
import json
import asyncio
from typing import Optional, List
from datetime import datetime

import httpx
import pandas as pd
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

app = FastAPI(title="Bulk Messaging Server", version="1.0.0")

# Templates
templates = Jinja2Templates(directory="templates")

# In-memory storage for configuration (in production, use a database)
config_store = {
    "email": {
        "sendgrid_api_key": "",
        "sender_email": "",
        "sender_name": ""
    },
    "whatsapp": {
        "api_url": "",
        "api_key": "",
        "instance_id": ""
    }
}

# Message history
message_history = []


class EmailConfig(BaseModel):
    sendgrid_api_key: str
    sender_email: str
    sender_name: str = ""


class WhatsAppConfig(BaseModel):
    api_url: str  # e.g., https://api.mywhats.cloud/v1
    api_key: str
    instance_id: str = ""


class BulkEmailRequest(BaseModel):
    subject: str
    body: str
    is_html: bool = False
    recipients: List[dict]  # [{"email": "...", "name": "...", "phone": "..."}]


class BulkWhatsAppRequest(BaseModel):
    message: str
    recipients: List[dict]  # [{"phone": "...", "name": "..."}]


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Render the main dashboard"""
    return templates.TemplateResponse("index.html", {
        "request": request,
        "config": config_store,
        "history": message_history[-20:]  # Last 20 messages
    })


@app.post("/api/config/email")
async def save_email_config(config: EmailConfig):
    """Save email configuration"""
    config_store["email"] = config.dict()
    return {"status": "success", "message": "Email configuration saved"}


@app.post("/api/config/whatsapp")
async def save_whatsapp_config(config: WhatsAppConfig):
    """Save WhatsApp configuration"""
    config_store["whatsapp"] = config.dict()
    return {"status": "success", "message": "WhatsApp configuration saved"}


@app.get("/api/config")
async def get_config():
    """Get current configuration (masked)"""
    return {
        "email": {
            "configured": bool(config_store["email"]["sendgrid_api_key"]),
            "sender_email": config_store["email"]["sender_email"],
            "sender_name": config_store["email"]["sender_name"]
        },
        "whatsapp": {
            "configured": bool(config_store["whatsapp"]["api_key"]),
            "api_url": config_store["whatsapp"]["api_url"],
            "instance_id": config_store["whatsapp"]["instance_id"]
        }
    }


@app.post("/api/parse-recipients")
async def parse_recipients(
    file: Optional[UploadFile] = File(None),
    text_data: Optional[str] = Form(None)
):
    """Parse recipients from Excel/CSV file or text input"""
    recipients = []

    if file:
        # Read file content
        content = await file.read()
        filename = file.filename.lower()

        try:
            if filename.endswith('.xlsx') or filename.endswith('.xls'):
                df = pd.read_excel(io.BytesIO(content))
            elif filename.endswith('.csv'):
                df = pd.read_csv(io.BytesIO(content))
            else:
                raise HTTPException(400, "Unsupported file format. Use .xlsx, .xls, or .csv")

            # Normalize column names
            df.columns = df.columns.str.lower().str.strip()

            # Map common column variations
            column_mapping = {
                'email': ['email', 'e-mail', 'email address', 'emailaddress', 'mail'],
                'name': ['name', 'full name', 'fullname', 'first name', 'firstname', 'contact'],
                'phone': ['phone', 'phone number', 'phonenumber', 'mobile', 'whatsapp', 'tel', 'telephone', 'cell']
            }

            for standard_name, variations in column_mapping.items():
                for col in df.columns:
                    if col in variations:
                        df = df.rename(columns={col: standard_name})
                        break

            # Convert to list of dicts
            for _, row in df.iterrows():
                recipient = {}
                if 'email' in df.columns:
                    recipient['email'] = str(row.get('email', '')).strip()
                if 'name' in df.columns:
                    recipient['name'] = str(row.get('name', '')).strip()
                if 'phone' in df.columns:
                    phone = str(row.get('phone', '')).strip()
                    # Clean phone number
                    phone = ''.join(c for c in phone if c.isdigit() or c == '+')
                    recipient['phone'] = phone

                if recipient.get('email') or recipient.get('phone'):
                    recipients.append(recipient)

        except Exception as e:
            raise HTTPException(400, f"Error parsing file: {str(e)}")

    elif text_data:
        # Parse text input (one entry per line)
        # Format: email,name,phone or just email or just phone
        lines = text_data.strip().split('\n')
        for line in lines:
            line = line.strip()
            if not line:
                continue

            parts = [p.strip() for p in line.split(',')]
            recipient = {}

            for part in parts:
                if '@' in part:
                    recipient['email'] = part
                elif part.replace('+', '').replace(' ', '').replace('-', '').isdigit():
                    phone = ''.join(c for c in part if c.isdigit() or c == '+')
                    recipient['phone'] = phone
                else:
                    recipient['name'] = part

            if recipient.get('email') or recipient.get('phone'):
                recipients.append(recipient)

    return {"recipients": recipients, "count": len(recipients)}


@app.post("/api/send/email")
async def send_bulk_email(request: BulkEmailRequest):
    """Send bulk emails via SendGrid REST API"""
    if not config_store["email"]["sendgrid_api_key"]:
        raise HTTPException(400, "Email not configured. Please set SendGrid API key first.")

    results = {"success": 0, "failed": 0, "errors": []}

    async with httpx.AsyncClient(timeout=30.0) as client:
        for recipient in request.recipients:
            if not recipient.get('email'):
                continue

            try:
                # Personalize message with name if available
                body = request.body
                if recipient.get('name'):
                    body = body.replace('{{name}}', recipient['name'])
                    body = body.replace('{name}', recipient['name'])

                subject = request.subject
                if recipient.get('name'):
                    subject = subject.replace('{{name}}', recipient['name'])
                    subject = subject.replace('{name}', recipient['name'])

                # Build SendGrid API payload
                from_email = {"email": config_store["email"]["sender_email"]}
                if config_store["email"]["sender_name"]:
                    from_email["name"] = config_store["email"]["sender_name"]

                to_email = {"email": recipient['email']}
                if recipient.get('name'):
                    to_email["name"] = recipient['name']

                content_type = "text/html" if request.is_html else "text/plain"

                payload = {
                    "personalizations": [{"to": [to_email]}],
                    "from": from_email,
                    "subject": subject,
                    "content": [{"type": content_type, "value": body}]
                }

                response = await client.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {config_store['email']['sendgrid_api_key']}",
                        "Content-Type": "application/json"
                    }
                )

                if response.status_code in [200, 201, 202]:
                    results["success"] += 1
                else:
                    results["failed"] += 1
                    results["errors"].append({
                        "email": recipient['email'],
                        "error": f"Status: {response.status_code}, Response: {response.text[:200]}"
                    })

            except Exception as e:
                results["failed"] += 1
                results["errors"].append({
                    "email": recipient['email'],
                    "error": str(e)
                })

            # Small delay to avoid rate limiting
            await asyncio.sleep(0.1)

    # Log to history
    message_history.append({
        "type": "email",
        "timestamp": datetime.now().isoformat(),
        "subject": request.subject,
        "total": len(request.recipients),
        "success": results["success"],
        "failed": results["failed"]
    })

    return results


@app.post("/api/send/whatsapp")
async def send_bulk_whatsapp(request: BulkWhatsAppRequest):
    """Send bulk WhatsApp messages via configured API (mywhats.cloud or similar)"""
    if not config_store["whatsapp"]["api_key"]:
        raise HTTPException(400, "WhatsApp not configured. Please set API credentials first.")

    api_url = config_store["whatsapp"]["api_url"].rstrip('/')
    api_key = config_store["whatsapp"]["api_key"]
    instance_id = config_store["whatsapp"]["instance_id"]

    results = {"success": 0, "failed": 0, "errors": []}

    async with httpx.AsyncClient(timeout=30.0) as client:
        for recipient in request.recipients:
            if not recipient.get('phone'):
                continue

            try:
                # Personalize message with name if available
                message = request.message
                if recipient.get('name'):
                    message = message.replace('{{name}}', recipient['name'])
                    message = message.replace('{name}', recipient['name'])

                phone = recipient['phone']
                # Ensure phone has country code
                if not phone.startswith('+'):
                    phone = '+' + phone

                # Generic API call structure - adjust based on mywhats.cloud docs
                # Common patterns for WhatsApp APIs:

                # Pattern 1: mywhats.cloud style
                payload = {
                    "phone": phone.replace('+', ''),
                    "message": message,
                    "instance_id": instance_id
                }

                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "X-API-Key": api_key  # Some APIs use this header instead
                }

                # Try the send endpoint
                send_url = f"{api_url}/send-message"

                response = await client.post(
                    send_url,
                    json=payload,
                    headers=headers
                )

                if response.status_code in [200, 201, 202]:
                    results["success"] += 1
                else:
                    results["failed"] += 1
                    results["errors"].append({
                        "phone": recipient['phone'],
                        "error": f"Status: {response.status_code}, Response: {response.text[:200]}"
                    })

            except Exception as e:
                results["failed"] += 1
                results["errors"].append({
                    "phone": recipient['phone'],
                    "error": str(e)
                })

            # Delay between messages (WhatsApp is strict about spam)
            await asyncio.sleep(1)

    # Log to history
    message_history.append({
        "type": "whatsapp",
        "timestamp": datetime.now().isoformat(),
        "message_preview": request.message[:50] + "..." if len(request.message) > 50 else request.message,
        "total": len(request.recipients),
        "success": results["success"],
        "failed": results["failed"]
    })

    return results


@app.post("/api/export/whatsapp-csv")
async def export_whatsapp_csv(recipients: List[dict]):
    """Export recipients as CSV for manual upload to WhatsApp tools"""
    df = pd.DataFrame(recipients)

    # Ensure phone column is properly formatted
    if 'phone' in df.columns:
        df['phone'] = df['phone'].apply(lambda x: '+' + str(x).replace('+', '') if pd.notna(x) else '')

    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False)

    return JSONResponse({
        "csv_content": csv_buffer.getvalue(),
        "filename": f"whatsapp_recipients_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    })


@app.get("/api/history")
async def get_history():
    """Get message sending history"""
    return {"history": message_history[-50:]}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
