import base64, json, time
import cv2, requests

class VLMClient:
    def __init__(self, url="http://localhost:11434", model="qwen3-vl:4b-instruct", timeout=30):
        self.url, self.model, self.timeout = url.rstrip("/") + "/api/chat", model, timeout

    @staticmethod
    def encode(bgr, width=640):
        h, w = bgr.shape[:2]
        small = cv2.resize(bgr, (width, int(h * width / w)))
        ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return base64.b64encode(buf).decode()

    def ask(self, system, user, image_bgr=None, as_json=True):
        msg = {"role": "user", "content": user}
        if image_bgr is not None:
            msg["images"] = [self.encode(image_bgr)]
        body = {"model": self.model, "stream": False, "options": {"temperature": 0},
                "messages": [{"role": "system", "content": system}, msg]}
        if as_json:
            body["format"] = "json"
        t = time.time()
        r = requests.post(self.url, json=body, timeout=self.timeout)
        r.raise_for_status()
        text = r.json()["message"]["content"]
        return (json.loads(text) if as_json else text), time.time() - t
