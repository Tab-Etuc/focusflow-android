from dataclasses import dataclass,field
from email.message import EmailMessage
import hashlib
import hmac
import os
import smtplib
import ssl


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
        return cls(os.getenv("FOCUSFLOW_SMTP_HOST",""),int(os.getenv("FOCUSFLOW_SMTP_PORT","587")),
                   os.getenv("FOCUSFLOW_SMTP_USER",""),os.getenv("FOCUSFLOW_SMTP_PASSWORD",""),
                   os.getenv("FOCUSFLOW_SMTP_FROM",""),os.getenv("FOCUSFLOW_RESET_HMAC",""))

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
