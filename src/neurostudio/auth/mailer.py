"""SMTP transport for the operator-configured, canonical HTTPS origin."""

from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import os
from pathlib import Path
import smtplib
import ssl

from .routes import Registration


@dataclass(frozen=True)
class Mailer:
    host: str
    port: int
    sender: str
    mode: str
    username: str | None = field(repr=False)
    password: str | None = field(repr=False)
    context: ssl.SSLContext = field(repr=False)

    @classmethod
    def configured(cls):
        values = {
            k.removeprefix("NEUROSTUDIO_SMTP_"): v
            for k, v in os.environ.items()
            if k.startswith("NEUROSTUDIO_SMTP_") and v
        }
        if not values:
            return None
        mode = values.get("SECURITY", "starttls")
        host = values.get("HOST", "").strip()
        try:
            port = int(values.get("PORT", "465" if mode == "ssl" else "587"))
            sender = Registration.validate_email(values.get("FROM", "").strip())
        except ValueError:
            raise ValueError(
                "Check NEUROSTUDIO_SMTP_FROM and NEUROSTUDIO_SMTP_PORT."
            ) from None
        if (
            not host
            or any(c.isspace() for c in host)
            or not 1 <= port <= 65535
            or mode not in {"ssl", "starttls"}
            or len(sender) > 254
        ):
            raise ValueError("Configure SMTP host, port and ssl or starttls.")
        password = values.get("PASSWORD")
        if file := values.get("PASSWORD_FILE"):
            if password:
                raise ValueError("Use only one SMTP password source.")
            try:
                password = Path(file).read_text(encoding="utf-8").rstrip("\r\n")
            except (OSError, UnicodeError):
                raise ValueError("Cannot read SMTP password file.") from None
        if bool(values.get("USER")) != bool(password):
            raise ValueError(
                "Configure both SMTP username and password, or use a trusted relay."
            )
        try:
            context = ssl.create_default_context(cafile=values.get("CA_FILE"))
        except OSError:
            raise ValueError("Cannot read SMTP CA file.") from None
        return cls(host, port, sender, mode, values.get("USER"), password, context)

    def send(self, email: str, purpose: str, link: str, minutes: int):
        vi, en = {
            "verify": ("Xác minh email", "Verify your email"),
            "reset": ("Đặt lại mật khẩu", "Reset your password"),
            "change": ("Xác nhận email mới", "Confirm your new email"),
        }[purpose]
        msg = EmailMessage()
        msg["Subject"] = "LAILA · " + vi + " / " + en
        msg["From"] = "LAILA <" + self.sender + ">"
        msg["To"] = email
        msg["Date"] = formatdate(localtime=False)
        msg["Message-ID"] = make_msgid(domain=self.sender.split("@")[-1])
        msg.set_content(
            f"{vi} cho tài khoản LAILA của bạn. Liên kết dùng một lần trong {minutes} phút.\n"
            "Nếu không yêu cầu, hãy bỏ qua thư này. Đừng chuyển tiếp liên kết.\n\n"
            f"{link}\n\n"
            f"{en} for LAILA. This single-use link expires in {minutes} minutes.\n"
            "If you did not request this, ignore the message. Do not forward the link.\n",
            cte="base64",
        )
        if self.mode == "ssl":
            server = smtplib.SMTP_SSL(
                self.host, self.port, timeout=10, context=self.context
            )
        else:
            server = smtplib.SMTP(self.host, self.port, timeout=10)
        with server:
            if self.mode == "starttls":
                server.starttls(context=self.context)
            if self.username:
                server.login(self.username, self.password)
            server.send_message(msg, from_addr=self.sender, to_addrs=[email])
