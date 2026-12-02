// OmniQuad - Dual-Mode Wheel-Legged Quadruped
// Author: Umar Bin Muzzafar

import { useEffect, useRef, useState } from "react";
import { View, Text, Pressable, Platform } from "react-native";
import { StyleSheet, useUnistyles } from "react-native-unistyles";
import { createText, createContainer, createShadow } from "@/styles/themeComponents";
import Button from "@/components/primatives/Button";
import { useDataStore } from "@/services/data/useDataStore";
import { sendMessage } from "@/services/data/useData";
import { Command, ControlMessage } from "@/services/data/dataTypes";

/*
  Drive panel: lets the UI control the robot through the "touch" input channel
  (UI -> server.py -> ZMQ :5560 -> input/touch.py -> main.py).

  Axis conventions (measured in the MuJoCo sim):
    leftY  > 0  walk forward          (Pose mode: pitch)
    leftX  > 0  strafe LEFT           (Pose mode: roll)
    rightX > 0  turn RIGHT            (Pose mode: yaw)

  While the UI has control it streams a message every SEND_INTERVAL_MS. The robot
  program zeroes velocities if messages stop for ~1 s (tab closed, network drop).

  OmniQuad legs <-> wheels: the "Locomotion" buttons (or the M key) switch modes. The same
  move keys drive in both modes: W/S forward/back, A/D turn. On wheels the robot steers
  like a tank, so strafe (Q/E) does nothing. Switching takes ~3 s (kneel, then tuck the
  shins); the robot only switches from Pose or Walk, so the panel walks it there first.
*/

const SEND_INTERVAL_MS = 50;
const AUTO_WALK_COOLDOWN_MS = 1000;

type Dir = "fwd" | "back" | "turnL" | "turnR" | "strafeL" | "strafeR";

const KEY_TO_DIR: Record<string, Dir> = {
  ArrowUp: "fwd", w: "fwd", W: "fwd",
  ArrowDown: "back", s: "back", S: "back",
  ArrowLeft: "turnL", a: "turnL", A: "turnL",
  ArrowRight: "turnR", d: "turnR", D: "turnR",
  q: "strafeL", Q: "strafeL",
  e: "strafeR", E: "strafeR",
};

const SPEEDS = [
  { label: "Slow", value: 0.25 },
  { label: "Med", value: 0.5 },
  { label: "Fast", value: 1.0 },
];

const clamp = (v: number) => Math.max(-1, Math.min(1, v));
const isWheelState = (st?: string) => st === "wheel" || st === "wheel_transition";

export default function DriveControls() {
  const connection = useDataStore((s) => s.status);
  const motionState = useDataStore((s) => s.data?.status?.motion?.state);
  const inputState = useDataStore((s) => s.data?.status?.input?.state);

  const [active, setActive] = useState(false);
  const [speed, setSpeed] = useState(0.5);
  const [held, setHeld] = useState<Set<Dir>>(new Set());

  const heldRef = useRef<Set<Dir>>(new Set());
  const speedRef = useRef(speed);
  const activeRef = useRef(active);
  const queueRef = useRef<Command[]>([]);
  const poseModeRef = useRef(false);
  const motionStateRef = useRef<string | undefined>(motionState);
  const lastAutoWalkRef = useRef(0);
  const wantWalkRef = useRef(false);
  const wantWheelRef = useRef(false);

  speedRef.current = speed;
  activeRef.current = active;
  motionStateRef.current = motionState;

  const connected = connection === "connected";

  const takeControl = () => {
    if (!activeRef.current) {
      queueRef.current.push(Command.TOUCH_INPUT);
      activeRef.current = true;
      setActive(true);
    }
  };

  const releaseControl = () => {
    heldRef.current = new Set();
    setHeld(new Set());
    queueRef.current = [];
    activeRef.current = false;
    setActive(false);
    sendRaw({ leftX: 0, leftY: 0, rightX: 0, rightY: 0, command: Command.GAMEPAD_INPUT });
  };

  const sendCommand = (command: Command) => {
    takeControl();
    if (command === Command.POSE) poseModeRef.current = true;
    if (command === Command.WALK || command === Command.STAND || command === Command.SIT) {
      poseModeRef.current = false;
    }
    // The robot's state machine only allows Walk from Pose: Sit -> Stand -> (Pose, ~2 s) -> Walk.
    // The Walk button therefore sets a goal that the send loop works towards.
    if (command === Command.WALK) {
      wantWalkRef.current = true;
      wantWheelRef.current = false;
      lastAutoWalkRef.current = 0;
      return;
    }
    // Wheels: only reachable from Pose/Walk, so this is also a goal the send loop works towards.
    if (command === Command.WHEEL_MODE) {
      poseModeRef.current = false;
      wantWalkRef.current = false;
      wantWheelRef.current = true;
      lastAutoWalkRef.current = 0;
      return;
    }
    wantWalkRef.current = false;
    wantWheelRef.current = false;
    queueRef.current.push(command);
  };

  const press = (dir: Dir) => {
    takeControl();
    if (heldRef.current.has(dir)) return;
    heldRef.current = new Set(heldRef.current).add(dir);
    setHeld(heldRef.current);
  };

  const release = (dir: Dir) => {
    if (!heldRef.current.has(dir)) return;
    const next = new Set(heldRef.current);
    next.delete(dir);
    heldRef.current = next;
    setHeld(next);
  };

  /* Stream control messages while the UI has control. */
  useEffect(() => {
    if (!active || !connected) return;
    const timer = setInterval(() => {
      const h = heldRef.current;
      const v = speedRef.current;
      const moving = h.size > 0;

      const st = motionStateRef.current;
      const onWheels = isWheelState(st);
      // Moving from Sit/Stand/idle-Pose means "walk" (unless the user chose Pose to tilt the body,
      // or the robot is on its wheels, where the same keys roll it instead).
      if (moving && !poseModeRef.current && !onWheels && !wantWheelRef.current) wantWalkRef.current = true;
      const due = Date.now() - lastAutoWalkRef.current > AUTO_WALK_COOLDOWN_MS;
      if (wantWheelRef.current) {
        if (onWheels) {
          wantWheelRef.current = false;
        } else if (due) {
          lastAutoWalkRef.current = Date.now();
          if (st === "sit" || st === "standby") queueRef.current.push(Command.STAND);
          else if (st === "pose" || st === "walk") queueRef.current.push(Command.WHEEL_MODE);
        }
      } else if (st === "walk") {
        wantWalkRef.current = false;
      } else if (wantWalkRef.current && due) {
        lastAutoWalkRef.current = Date.now();
        if (st === "sit" || st === "standby") queueRef.current.push(Command.STAND);
        else if (st === "pose") queueRef.current.push(Command.WALK);
        else if (st === "wheel") queueRef.current.push(Command.LEG_MODE);
        // "stand" / "transition" / "wheel_transition": wait for the robot to finish, then try again.
      }

      const msg: ControlMessage = {
        leftY: clamp(((h.has("fwd") ? 1 : 0) - (h.has("back") ? 1 : 0)) * v),
        // no strafing on wheels (skid steer)
        leftX: onWheels ? 0 : clamp(((h.has("strafeL") ? 1 : 0) - (h.has("strafeR") ? 1 : 0)) * v),
        rightX: clamp(((h.has("turnR") ? 1 : 0) - (h.has("turnL") ? 1 : 0)) * v),
        rightY: 0,
        command: queueRef.current.shift() ?? Command.NO_UPDATE,
      };
      sendRaw(msg);
    }, SEND_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [active, connected]);

  /* Keyboard driving (web). */
  useEffect(() => {
    if (Platform.OS !== "web" || typeof window === "undefined") return;
    const isTyping = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      return !!t && ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName);
    };
    const onDown = (e: KeyboardEvent) => {
      if ((e.key === "m" || e.key === "M") && !isTyping(e) && !e.repeat) {
        e.preventDefault();
        sendCommand(isWheelState(motionStateRef.current) || wantWheelRef.current ? Command.LEG_MODE : Command.WHEEL_MODE);
        return;
      }
      const dir = KEY_TO_DIR[e.key];
      if (!dir || isTyping(e)) return;
      e.preventDefault();
      press(dir);
    };
    const onUp = (e: KeyboardEvent) => {
      const dir = KEY_TO_DIR[e.key];
      if (!dir) return;
      release(dir);
    };
    const onBlur = () => {
      heldRef.current = new Set();
      setHeld(new Set());
    };
    window.addEventListener("keydown", onDown);
    window.addEventListener("keyup", onUp);
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("keydown", onDown);
      window.removeEventListener("keyup", onUp);
      window.removeEventListener("blur", onBlur);
    };
  }, []);

  /* Hand control back when leaving the page. */
  useEffect(() => {
    return () => {
      if (activeRef.current) {
        sendRaw({ leftX: 0, leftY: 0, rightX: 0, rightY: 0, command: Command.GAMEPAD_INPUT });
      }
    };
  }, []);

  const state = motionState ?? "N/A";
  const onWheels = isWheelState(motionState);

  return (
    <View style={styles.panel}>
      <View style={styles.header}>
        <Text style={styles.title}>Drive</Text>
        <Text style={styles.hint}>
          {!connected
            ? "Not connected"
            : active
              ? `UI in control · ${state} · input: ${inputState ?? "N/A"}`
              : "Press a button or arrow key to take control"}
        </Text>
        <Button
          label={active ? "Release" : "Take Control"}
          buttonType={active ? "warning" : "action"}
          isSelected={active}
          disabled={!connected}
          onPress={() => (active ? releaseControl() : takeControl())}
        />
      </View>

      <View style={styles.body}>
        <View style={styles.group}>
          <Text style={styles.label}>Locomotion</Text>
          <View style={styles.row}>
            <Button
              label="Legs"
              buttonType="navigation"
              isSelected={!onWheels}
              disabled={!connected}
              onPress={() => sendCommand(Command.LEG_MODE)}
            />
            <Button
              label="Wheels"
              buttonType="navigation"
              isSelected={onWheels}
              disabled={!connected}
              onPress={() => sendCommand(Command.WHEEL_MODE)}
            />
          </View>
          <Text style={styles.small}>
            {state === "wheel_transition" ? "Switching… (kneel / tuck shins, ~3 s)" : "M toggles · takes ~3 s"}
          </Text>
          <Text style={styles.label}>Mode</Text>
          <View style={styles.row}>
            {[
              { label: "Stand", cmd: Command.STAND, state: "stand" },
              { label: "Sit", cmd: Command.SIT, state: "sit" },
              { label: "Walk", cmd: Command.WALK, state: "walk" },
              { label: "Pose", cmd: Command.POSE, state: "pose" },
            ].map((m) => (
              <Button
                key={m.label}
                label={m.label}
                buttonType="navigation"
                isSelected={state === m.state}
                disabled={!connected || (onWheels && m.cmd !== Command.WALK)}
                onPress={() => sendCommand(m.cmd)}
              />
            ))}
          </View>
          <Text style={styles.label}>Gait</Text>
          <View style={styles.row}>
            <Button label="Trot" buttonType="navigation" disabled={!connected} onPress={() => sendCommand(Command.GAIT_TROT)} />
            <Button label="Crawl" buttonType="navigation" disabled={!connected} onPress={() => sendCommand(Command.GAIT_CRAWL)} />
          </View>
        </View>

        <View style={styles.group}>
          <Text style={styles.label}>Move (hold)</Text>
          <View style={styles.pad}>
            <View style={styles.row}>
              <HoldButton label="⇤ Q" dir="strafeL" held={held} press={press} release={release} disabled={!connected} />
              <HoldButton label="▲ W" dir="fwd" held={held} press={press} release={release} disabled={!connected} />
              <HoldButton label="E ⇥" dir="strafeR" held={held} press={press} release={release} disabled={!connected} />
            </View>
            <View style={styles.row}>
              <HoldButton label="◀ A" dir="turnL" held={held} press={press} release={release} disabled={!connected} />
              <HoldButton label="▼ S" dir="back" held={held} press={press} release={release} disabled={!connected} />
              <HoldButton label="D ▶" dir="turnR" held={held} press={press} release={release} disabled={!connected} />
            </View>
          </View>
          <Text style={styles.small}>
            {onWheels
              ? "On wheels: W/S or ↑/↓ roll · A/D or ←/→ turn (tank steer, no strafe)"
              : "W/S or ↑/↓ walk · A/D or ←/→ turn · Q/E strafe"}
          </Text>
        </View>

        <View style={styles.group}>
          <Text style={styles.label}>Speed</Text>
          <View style={styles.row}>
            {SPEEDS.map((s) => (
              <Button
                key={s.label}
                label={s.label}
                buttonType="navigation"
                isSelected={speed === s.value}
                onPress={() => setSpeed(s.value)}
              />
            ))}
          </View>
          <Text style={styles.small}>In Pose mode the move keys tilt and twist the body instead.</Text>
        </View>
      </View>
    </View>
  );
}

function sendRaw(msg: ControlMessage) {
  sendMessage(JSON.stringify(msg));
}

function HoldButton({
  label, dir, held, press, release, disabled,
}: {
  label: string;
  dir: Dir;
  held: Set<Dir>;
  press: (d: Dir) => void;
  release: (d: Dir) => void;
  disabled: boolean;
}) {
  const { theme } = useUnistyles();
  const on = held.has(dir);
  return (
    <Pressable
      disabled={disabled}
      onPressIn={() => press(dir)}
      onPressOut={() => release(dir)}
      style={[
        styles.holdButton,
        {
          backgroundColor: disabled
            ? theme.colors.button.disabled.background
            : on ? theme.colors.button.active : theme.colors.button.background,
          borderColor: disabled ? theme.colors.button.disabled.border : theme.colors.button.variants.navigation,
        },
      ]}
    >
      <Text
        style={[
          styles.holdText,
          { color: disabled ? theme.colors.button.disabled.text : on ? theme.colors.text.inverse : theme.colors.button.text },
        ]}
      >
        {label}
      </Text>
    </Pressable>
  );
}

const styles = StyleSheet.create((theme) => ({
  panel: {
    ...createContainer(theme, "card"),
    gap: theme.gap.control,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: theme.gap.control,
  },
  title: {
    color: theme.colors.text.primary,
    ...createText(theme, "header2"),
  },
  hint: {
    flex: 1,
    minWidth: 160,
    color: theme.colors.text.secondary,
    ...createText(theme, "mono"),
  },
  body: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: theme.gap.surface,
  },
  group: {
    flexGrow: 1,
    flexBasis: 220,
    gap: theme.gap.inset,
  },
  label: {
    color: theme.colors.text.secondary,
    ...createText(theme, "secondary"),
    fontFamily: "OrbitronBold",
  },
  small: {
    color: theme.colors.text.secondary,
    ...createText(theme, "secondary"),
  },
  row: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: theme.gap.control,
  },
  pad: {
    gap: theme.gap.control,
  },
  holdButton: {
    minWidth: 64,
    alignItems: "center",
    paddingHorizontal: theme.padding.control.horizontal,
    paddingVertical: theme.padding.control.vertical,
    borderRadius: theme.radius.control,
    borderWidth: theme.borderWidth.control,
    ...createShadow(theme, "small"),
    userSelect: "none",
  } as any,
  holdText: {
    ...createText(theme, "control"),
  },
}));
