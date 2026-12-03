"""Install the signed release on the dedicated emulator and verify login over public HTTPS."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time
from xml.etree import ElementTree as ET


def main():
    root=Path(__file__).resolve().parents[1]
    sdk=Path(os.environ.get("ANDROID_HOME",str(Path.home()/"Android/Sdk")))
    serial=os.environ.get("ANDROID_SERIAL","emulator-5556")
    if not serial.startswith("emulator-"):
        raise SystemExit("Use the dedicated test emulator")
    adb=[str(sdk/"platform-tools/adb"),"-s",serial]
    def run(*args):
        result=subprocess.run(adb+list(args),capture_output=True,text=True,timeout=20)
        if result.returncode:
            raise RuntimeError("ADB command failed")
        return result.stdout
    subprocess.run(adb+["uninstall","tw.focusflow.android"],capture_output=True,timeout=20)
    run("install",str(root/"data/releases/focusflow.apk"))
    run("shell","am","start","-W","-n","tw.focusflow.android/.MainActivity")
    def tree():
        run("shell","uiautomator","dump","/sdcard/focusflow-ui.xml")
        return ET.fromstring(run("exec-out","cat","/sdcard/focusflow-ui.xml"))
    def find(text,clickable=False):
        for _ in range(10):
            try:
                hierarchy=tree()
                parents={child:parent for parent in hierarchy.iter() for child in parent}
                for node in hierarchy.iter("node"):
                    if node.get("text")==text or node.get("content-desc")==text:
                        if not clickable:
                            return node
                        target=node
                        while target is not None:
                            if target.get("clickable")=="true":
                                return target
                            target=parents.get(target)
            except (RuntimeError,ET.ParseError):
                pass
            time.sleep(.4)
        raise RuntimeError("UI element unavailable: "+text)
    def click(node):
        coords=list(map(int,re.findall(r"\d+",node.get("bounds",""))))
        x,y=(coords[0]+coords[2])//2,(coords[1]+coords[3])//2
        run("shell","input","tap",str(x),str(y))
    account=json.loads((Path.home()/".config/focusflow/demo-credentials.json").read_text())["student"]
    def field(password):
        return next(n for n in tree().iter("node")
                    if n.get("class")=="android.widget.EditText"
                    and (n.get("password")=="true")==password)

    def enter(value,password=False):
        # Compose can drop or duplicate early key events before focus settles.
        for _ in range(3):
            click(field(password))
            time.sleep(.8)
            run("shell","input","keyevent","123")
            run("shell","input","keyevent",*(["67"]*(len(value)+16)))
            for start in range(0,len(value),4):
                run("shell","input","text",shlex.quote(value[start:start+4]))
                time.sleep(.12)
            run("shell","input","keyevent","4")
            time.sleep(.3)
            actual=field(password).get("text","")
            if (len(actual)==len(value) if password else actual==value):
                return
        raise RuntimeError("Login field input verification failed")

    find("Email")
    enter(account["email"])
    enter(account["password"],password=True)
    click(find("登入",clickable=True))
    find("你好，FocusFlow student")
    click(find("我的課程",clickable=True))
    find("資料庫系統｜SQL JOIN 示範")
    print("Signed release installed; public HTTPS student login and course list passed.")


if __name__=="__main__":
    main()
