from unittest.mock import patch


def test_email_config_endpoint(signed_in):
    res = signed_in.get("/api/v1/emails/config")
    assert res.status_code == 200
    data = res.json()
    assert "smtp_host" in data
    assert "smtp_port" in data
    assert "smtp_user" in data
    assert "configured" in data


def test_email_template_generation(signed_in, buyer_payload):
    # Default tester template
    res = signed_in.get("/api/v1/emails/template?recipient_email=test@example.com")
    assert res.status_code == 200
    data = res.json()
    assert "Outbound SMTP Test Email" in data["subject"]
    assert data["recipient_email"] == "test@example.com"

    # Buyer tailored template
    buyer_res = signed_in.post("/api/v1/buyers", json=buyer_payload)
    buyer = buyer_res.json()

    res_buyer = signed_in.get(f"/api/v1/emails/template?buyer_id={buyer['id']}")
    assert res_buyer.status_code == 200
    b_data = res_buyer.json()
    assert buyer["name"] in b_data["subject"]
    assert "Granite" in b_data["body"]


def test_send_email_mocked_success(signed_in, buyer_payload):
    buyer_res = signed_in.post("/api/v1/buyers", json=buyer_payload)
    buyer = buyer_res.json()

    payload = {
        "recipient_email": "procurement@graniteclient.co.uk",
        "recipient_name": "James Stone",
        "subject": "Supply of Indian Granite Slabs",
        "body": "Dear James,\nWe would like to introduce our direct factory supply.",
        "buyer_id": buyer["id"],
    }

    with patch("app.api.emails.send_smtp_email", return_value=(True, "Email sent successfully.")):
        res = signed_in.post("/api/v1/emails/send", json=payload)
        assert res.status_code == 200
        result = res.json()
        assert result["success"] is True
        assert result["message"] == "Email sent successfully."
        assert result["log"]["recipient_email"] == payload["recipient_email"]
        assert result["log"]["status"] == "sent"

    # Check logs
    logs_res = signed_in.get(f"/api/v1/emails/logs?buyer_id={buyer['id']}")
    assert logs_res.status_code == 200
    logs = logs_res.json()
    assert len(logs) >= 1
    assert logs[0]["recipient_email"] == payload["recipient_email"]


def test_send_email_mocked_failure(signed_in):
    payload = {
        "recipient_email": "fail@test.com",
        "recipient_name": "Test Fail",
        "subject": "Testing Failure Capture",
        "body": "This is a failure test.",
    }

    error_msg = "Microsoft 365 Authentication Error (5.7.139): Authenticated SMTP is currently disabled"
    with patch("app.api.emails.send_smtp_email", return_value=(False, error_msg)):
        res = signed_in.post("/api/v1/emails/send", json=payload)
        assert res.status_code == 200
        result = res.json()
        assert result["success"] is False
        assert "5.7.139" in result["message"]
        assert result["log"]["status"] == "failed"
