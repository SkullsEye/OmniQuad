import json, threading
import numpy as np, cv2, yaml, rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from sensor_msgs.msg import Image, CompressedImage
from std_msgs.msg import String
from cv_bridge import CvBridge
from omniquad_interfaces.action import ExecuteSkill
from omniquad_interfaces.msg import RobotStatus
from .vlm_client import VLMClient
from .validator import validate

MOTION_SKILLS = {"stop", "walk", "turn", "set_mode", "go_to"}
MAX_REPLANS = 3

def wait(fut, timeout):
    ev = threading.Event()
    fut.add_done_callback(lambda _: ev.set())
    ev.wait(timeout)
    return fut.result() if fut.done() else None

class Brain(Node):
    def __init__(self):
        super().__init__("brain_node")
        p = lambda n, d: self.declare_parameter(n, d).value
        self.vlm = VLMClient(p("ollama_url", "http://localhost:11434"), p("model", "qwen3-vl:4b-instruct"))
        cfg = p("config_dir", "")
        places_yaml = yaml.safe_load(open(f"{cfg}/places.yaml"))
        self.places, self.routes = places_yaml["places"], places_yaml.get("routes", {})
        skills_txt = open(f"{cfg}/skills.yaml").read()
        self.system = (open(p("prompt_file", "")).read()
                       .replace("{SKILLS}", skills_txt)
                       .replace("{PLACES}", ", ".join(self.places))
                       .replace("{ROUTES}", ", ".join(self.routes)))
        cb = ReentrantCallbackGroup()
        self.bridge, self.frame, self.status = CvBridge(), None, "unknown"
        if p("image_compressed", False):
            self.create_subscription(CompressedImage, p("image_topic", "/camera/image_raw/compressed"),
                                     self.on_jpeg, 2, callback_group=cb)
        else:
            self.create_subscription(Image, p("image_topic", "/camera/image_raw"),
                                     self.on_image, 2, callback_group=cb)
        self.create_subscription(RobotStatus, "/omniquad/status", self.on_status, 5, callback_group=cb)
        self.create_subscription(String, "/omniquad/command", self.on_command, 5, callback_group=cb)
        self.say_pub = self.create_publisher(String, "/omniquad/say", 5)
        self.log_pub = self.create_publisher(String, "/omniquad/brain_log", 5)
        self.skills = ActionClient(self, ExecuteSkill, p("skill_action", "/omniquad/execute_skill"),
                                   callback_group=cb)
        self.busy = threading.Lock()
        self.confirm_event, self.confirm_answer, self.awaiting_confirm = threading.Event(), "", False
        self.pending_cmd = None
        self.get_logger().info("brain ready")

    def on_image(self, m):  self.frame = self.bridge.imgmsg_to_cv2(m, "bgr8")
    def on_jpeg(self, m):   self.frame = cv2.imdecode(np.frombuffer(m.data, np.uint8), cv2.IMREAD_COLOR)
    def on_status(self, m): self.status = f"mode={m.mode}, skill={m.current_skill}, last={m.last_result}"

    def say(self, text):
        if text:
            self.say_pub.publish(String(data=text))
            self.get_logger().info(f"SAY: {text}")

    def on_command(self, m):
        if self.awaiting_confirm:                 # this message answers "Shall I go?"
            self.confirm_answer = m.data
            self.confirm_event.set()
            return
        words = {w.strip(".,!?") for w in m.data.lower().split()}
        if words and words <= (self.YES_WORDS | self.NO_WORDS):   # a late yes/no with nothing to confirm
            self.say("There is nothing to confirm right now. Please give the command again.")
            return
        if not self.busy.acquire(blocking=False):
            self.say("I'm busy. Say stop to cancel.")
            return
        threading.Thread(target=self.handle_command, args=(m.data,), daemon=True).start()

    def plan_for(self, text):
        user = f"Robot status: {self.status}\n{text}"
        raw, secs = self.vlm.ask(self.system, user, self.frame)
        plan, err = validate(raw, self.places, self.routes)
        if err:                                   # one retry with the error shown to the model
            raw, s2 = self.vlm.ask(self.system, f"{user}\nYour last reply was invalid: {err}. Reply again.", self.frame)
            secs += s2
            plan, err = validate(raw, self.places, self.routes)
        self.log_pub.publish(String(data=json.dumps({"input": text, "raw": raw, "error": err, "seconds": round(secs, 2)})))
        return plan, err

    def handle_command(self, text):
        try:
            prompt = f"Command: \"{text}\""
            for attempt in range(MAX_REPLANS):
                plan, err = self.plan_for(prompt)
                if plan is None:
                    self.say("Sorry, I didn't understand that.")
                    return
                if attempt == 0 and any(s.skill in ("go_to", "patrol") for s in plan.plan):
                    self.say(f"{plan.say} Shall I go? Say yes or no.".strip())
                    if not self.wait_for_yes(timeout=30):
                        self.say("Okay, cancelled.")
                        return
                elif not any(s.skill == "say" for s in plan.plan):
                    self.say(plan.say)
                failed = None
                for step in plan.plan:
                    ok, reason = self.run_step(step.skill, step.args)
                    if not ok:
                        failed = f"{step.skill} {json.dumps(step.args)} failed: {reason}"
                        break
                if failed is None:
                    return
                prompt = f"Original command: \"{text}\"\nEvent: \"{failed}\""
            self.say("I couldn't finish that. Please help me.")
        except Exception as e:
            self.get_logger().error(f"brain error: {e}")
            self.say("Something went wrong.")
        finally:
            self.busy.release()
            nxt, self.pending_cmd = self.pending_cmd, None
            if nxt and self.busy.acquire(blocking=False):
                threading.Thread(target=self.handle_command, args=(nxt,), daemon=True).start()

    YES_WORDS = {"yes", "yeah", "yep", "ok", "okay", "go", "sure", "haan", "han", "ha", "ji"}
    NO_WORDS = {"no", "nope", "nah", "cancel", "stop", "nahi", "na", "dont", "don't"}

    def wait_for_yes(self, timeout=30):
        self.confirm_answer = ""
        self.confirm_event.clear()
        self.awaiting_confirm = True
        got = self.confirm_event.wait(timeout)
        self.awaiting_confirm = False
        words = {w.strip(".,!?") for w in self.confirm_answer.lower().split()}
        ok = got and bool(words & self.YES_WORDS)
        if got and not ok and not (words & self.NO_WORDS):
            self.pending_cmd = self.confirm_answer      # not a yes/no: run it as a new command
        self.log_pub.publish(String(data=json.dumps({"confirm": self.confirm_answer, "accepted": ok})))
        return ok

    def run_step(self, skill, args):
        if skill == "say":
            self.say(args["text"]); return True, "ok"
        if skill == "describe_scene":
            text, _ = self.vlm.ask("Describe what the robot camera sees in two short sentences.",
                                   "Describe the scene.", self.frame, as_json=False)
            self.say(text); return True, "ok"
        if skill == "find":
            return self.find(args["object"])
        if skill in MOTION_SKILLS:
            return self.execute(skill, args)
        return False, "not_implemented"           # patrol is added in Step 11

    def execute(self, skill, args, timeout=120):
        if not self.skills.wait_for_server(timeout_sec=2.0):
            return False, "executor_offline"
        goal = ExecuteSkill.Goal(skill=skill, args_json=json.dumps(args))
        gh = wait(self.skills.send_goal_async(goal), 5)
        if gh is None or not gh.accepted:
            return False, "rejected"
        res = wait(gh.get_result_async(), timeout)
        if res is None:
            gh.cancel_goal_async(); return False, "timeout"
        return res.result.success, res.result.reason

    def find(self, obj):
        q = f'Is there a {obj} in this image? Reply JSON: {{"found": true|false, "where": "left|center|right|none"}}'
        for _ in range(8):                         # 8 x 45 degrees = full circle
            ans, _ = self.vlm.ask("You check robot camera images.", q, self.frame)
            if ans.get("found"):
                self.say(f"I found a {obj} on the {ans.get('where', 'center')}.")
                return True, "ok"
            ok, r = self.execute("turn", {"angle_deg": 45})
            if not ok:
                return False, r
        self.say(f"I couldn't find a {obj}.")
        return False, "not_found"

def main():
    rclpy.init()
    node = Brain()
    ex = MultiThreadedExecutor()
    ex.add_node(node)
    ex.spin()

if __name__ == "__main__":
    main()
