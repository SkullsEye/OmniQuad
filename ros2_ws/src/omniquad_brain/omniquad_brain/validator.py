from typing import List, Literal
from pydantic import BaseModel, Field, ValidationError

class NoArgs(BaseModel): pass
class WalkArgs(BaseModel):
    distance_m: float = Field(ge=0.1, le=3.0)
    direction: Literal["forward", "back", "left", "right"]
class TurnArgs(BaseModel):
    angle_deg: float = Field(ge=-180, le=180)
class ModeArgs(BaseModel):
    mode: Literal["legs", "wheels"]
class PlaceArgs(BaseModel):
    place: str
class FindArgs(BaseModel):
    object: str = Field(min_length=1, max_length=30)
class RouteArgs(BaseModel):
    route: str
class SayArgs(BaseModel):
    text: str = Field(min_length=1, max_length=200)

ARGS = {"stop": NoArgs, "walk": WalkArgs, "turn": TurnArgs, "set_mode": ModeArgs,
        "go_to": PlaceArgs, "describe_scene": NoArgs, "find": FindArgs,
        "patrol": RouteArgs, "say": SayArgs}

class Step(BaseModel):
    skill: str
    args: dict = {}
class Plan(BaseModel):
    plan: List[Step] = Field(min_length=1, max_length=5)
    say: str = Field(default="", max_length=200)

def validate(raw, places, routes):
    """Returns (plan, None) if valid, or (None, error_text)."""
    if isinstance(raw, dict) and "skill" in raw:          # single step without "plan" wrapper
        raw = {"plan": [raw], "say": raw.get("say", "")}
    if isinstance(raw, dict):
        if not raw.get("plan") and raw.get("say"):          # talk-only reply with an empty plan
            raw = {"plan": [{"skill": "say", "args": {"text": str(raw["say"])}}], "say": ""}
        raw["say"] = str(raw.get("say") or "")[:200]        # trim over-long speech instead of failing
        for st in raw.get("plan") or []:
            if isinstance(st, dict) and st.get("skill") == "say" and isinstance(st.get("args"), dict):
                st["args"]["text"] = str(st["args"].get("text", ""))[:200]
    try:
        plan = Plan(**raw)
        for s in plan.plan:
            if s.skill not in ARGS:
                return None, f"unknown skill '{s.skill}'"
            s.args = ARGS[s.skill](**s.args).model_dump()
            if s.skill == "go_to" and s.args["place"] not in places:
                return None, f"unknown place '{s.args['place']}'"
            if s.skill == "patrol" and s.args["route"] not in routes:
                return None, f"unknown route '{s.args['route']}'"
        return plan, None
    except (ValidationError, TypeError) as e:
        return None, " / ".join(str(e).splitlines()[:3])   # say which field was wrong
