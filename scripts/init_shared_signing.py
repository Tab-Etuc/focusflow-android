"""Initialize the independent shared-client signing key, never overwrite existing keys."""
import os
from pathlib import Path
import secrets
import subprocess
import tempfile


def main():
    folder = Path.home() / ".config/focusflow-shared-signing"
    if folder.exists():
        if (folder / "release.jks").is_file() and (folder / "passphrase").is_file():
            print("Existing shared-client signing key retained")
            return
        raise SystemExit("Incomplete signing directory; restore the original key")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="focusflow-key-", dir=folder.parent) as directory:
        work = Path(directory)
        phrase = secrets.token_hex(32)
        env = {**os.environ, "FOCUSFLOW_SIGNING_PASSWORD": phrase}
        target = work / "release.jks"
        subprocess.run(["keytool", "-genkeypair", "-keystore", str(target), "-storetype", "PKCS12",
                        "-alias", "focusflow", "-keyalg", "RSA", "-keysize", "3072", "-validity", "10000",
                        "-dname", "CN=FocusFlow Shared, O=FocusFlow", "-storepass:env", "FOCUSFLOW_SIGNING_PASSWORD",
                        "-keypass:env", "FOCUSFLOW_SIGNING_PASSWORD", "-noprompt"], env=env, check=True)
        passfile = work / "passphrase"
        passfile.write_text(phrase)
        target.chmod(0o600)
        passfile.chmod(0o600)
        folder.mkdir(mode=0o700)
        try:
            target.replace(folder / "release.jks")
            passfile.replace(folder / "passphrase")
        except Exception:
            raise SystemExit("Signing directory created; preserve and inspect files before retrying")
    print("Shared-client signing key initialized; keep a secure offline backup.")


if __name__ == "__main__":
    main()
