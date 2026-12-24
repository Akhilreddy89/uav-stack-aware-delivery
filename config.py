"""Global constants for the UAV stack-aware delivery simulator (Phase-1 proof of concept)."""
DT = 0.1                    # simulation step (s)
T_SIM = 180.0               # one flight/run length (s)
N_STEPS = int(T_SIM / DT)
H_STEPS = 30                # predictor horizon = 3 s
REPLAN_STEPS = 5            # scheduler re-plans every 0.5 s
CHUNK = 32 * 1024           # application-level chunk size (bytes)
SNDBUF_SMALL = 128 * 1024   # small kernel send buffer used by priority baseline
H_COMMIT = 2.0              # seconds of predicted capacity allowed in the transport queue
W_CAP = 20.0                # cap on planning window (persistence assumption beyond the horizon)
LAST_CHANCE = 5.0           # seconds before deadline: fall back to alert-only
LAMBDA_DEFAULT = 3.0
ONE_WAY = 0.025

# Representation quality table (PLACEHOLDER: replace with offline YOLOv8n profiling in Stage II)
Q_REP = {"alert": 0.45, "roi": 0.85, "full": 1.0, "small": 1.0}
VALUE_SURVIVOR = 100.0
VALUE_ROUTINE = 10.0
VALUE_ALERT = 50.0
VALUE_TEL = 1.0

SEEDS = dict(train=list(range(0, 30)), val=list(range(100, 110)),
             test=list(range(200, 220)), ood=list(range(300, 310)))
