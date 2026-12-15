from dataclasses import dataclass,field
from email.message import EmailMessage
import hashlib
import hmac
import smtplib
import ssl

from backend.config import external_env


@dataclass(frozen=True)
class Mailer:
    host: str
    port: int
    username: str
    credential: str=field(repr=False)
    sender: str
    digest_key: str=field(repr=False)

    @classmethod
    def from_env(cls):
        env = external_env()
        return cls(env.get("FOCUSFLOW_SMTP_HOST") or "",int(env.get("FOCUSFLOW_SMTP_PORT") or "587"),
                   env.get("FOCUSFLOW_SMTP_USER") or "",env.get("FOCUSFLOW_SMTP_PASSWORD") or "",
                   env.get("FOCUSFLOW_SMTP_FROM") or "",env.get("FOCUSFLOW_RESET_HMAC") or "")

    @property
    def configured(self):
        return bool(self.host and self.sender and len(self.digest_key)>=32)

    def digest(self,user_id,code):
        return hmac.new(self.digest_key.encode(),f"{user_id}:{code}".encode(),hashlib.sha256).hexdigest()

    def send(self,email,code):
        message=EmailMessage()
        message["From"]=self.sender
        message["To"]=email
        message["Subject"]="FocusFlow 密碼重設驗證碼"
        message.set_content(f"驗證碼：{code}\n10 分鐘內有效。若未申請，請忽略此信。")
        context=ssl.create_default_context()
        connection=smtplib.SMTP_SSL(self.host,self.port,timeout=15,context=context) if self.port==465 else smtplib.SMTP(self.host,self.port,timeout=15)
        with connection as smtp:
            if self.port!=465:
                smtp.starttls(context=context)
            if self.username:
                smtp.login(self.username,self.credential)
            smtp.send_message(message)
