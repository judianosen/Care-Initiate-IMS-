from email.message import EmailMessage
import smtplib
import time

class EmailService:
    def __init__(self, host, port, user, password, use_tls=True, use_ssl=False):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.use_tls = use_tls
        self.use_ssl = use_ssl

    def _connect(self):
        if self.use_ssl:
            server = smtplib.SMTP_SSL(self.host, self.port, timeout=10)
        else:
            server = smtplib.SMTP(self.host, self.port, timeout=10)
            if self.use_tls:
                server.starttls()
        server.login(self.user, self.password)
        return server

    def send(self, to_email, subject, body):
        msg = EmailMessage()
        msg["From"] = self.user
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        with self._connect() as server:
            server.send_message(msg)