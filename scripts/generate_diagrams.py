"""Writes docs/diagrams/architecture.drawio (9 pages). Run: python scripts/generate_diagrams.py
Export: draw.io -x -f png -p <page, from 1> -o docs/diagrams/<n>.png docs/diagrams/architecture.drawio
"""

import pathlib
from xml.sax.saxutils import escape

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "diagrams" / "architecture.drawio"

# One color meaning on every page
OURS = "#1971C2"  # built in this repo
EXT = "#E8590C"  # outside systems and people's tools
DATA = "#2B8A3E"  # data stores, queues, caches
INFRA = "#495057"  # hosting, CI, network
RED = "#C92A2A"  # failure path
GREY = "#868E96"
FILL = {OURS: "#E7F5FF", EXT: "#FFF4E6", DATA: "#EBFBEE", INFRA: "#F1F3F5", RED: "#FFF5F5"}

# AWS architecture icon colors (official categories)
AWS_COMPUTE = "#ED7100"
AWS_DB = "#C925D1"
AWS_STORAGE = "#7AA116"
AWS_NET = "#8C4FFF"
AWS_SEC = "#DD344C"
AWS_MGMT = "#E7157B"
AWS_APP = "#E7157B"


class Page:
    def __init__(self, key, name, w=1500, h=900):
        self.key, self.name, self.w, self.h = key, name, w, h
        self.cells, self.n = [], 1

    def id(self):
        self.n += 1
        return f"{self.key}{self.n}"

    def add(self, style, value="", x=0, y=0, w=120, h=60, parent="1", edge=False, src=None, tgt=None, points=None):
        cid = self.id()
        a = f'id="{cid}" value="{escape(value, {chr(34): "&quot;"})}" style="{style}" parent="{parent}"'
        if edge:
            a += ' edge="1"' + (f' source="{src}"' if src else "") + (f' target="{tgt}"' if tgt else "")
            pts = ""
            if points:
                pts = '<Array as="points">' + "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in points) + "</Array>"
            geo = f'<mxGeometry relative="1" as="geometry">{pts}</mxGeometry>'
        else:
            a += ' vertex="1"'
            geo = f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
        self.cells.append(f"<mxCell {a}>{geo}</mxCell>")
        return cid

    def title(self, text, sub=""):
        self.add("text;html=1;fontSize=20;fontStyle=1;align=left;verticalAlign=middle;", text, 40, 16, 1000, 32)
        if sub:
            self.add(
                "text;html=1;fontSize=12;fontColor=#495057;align=left;verticalAlign=middle;", sub, 40, 46, 1300, 22
            )

    def box(self, label, x, y, w, h, color, bold=False, size=12):
        return self.add(
            f"rounded=1;arcSize=8;html=1;whiteSpace=wrap;fillColor={FILL.get(color, '#FFFFFF')};strokeColor={color};"
            f"strokeWidth=1.5;fontSize={size};{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def db(self, label, x, y, w=120, h=74, color=DATA):
        return self.add(
            f"shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=10;html=1;whiteSpace=wrap;fillColor={FILL[color]};"
            f"strokeColor={color};strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def queue(self, label, x, y, w=150, h=48):
        return self.add(
            f"shape=mxgraph.basic.layered_rect;dx=8;html=1;whiteSpace=wrap;fillColor={FILL[DATA]};strokeColor={DATA};"
            "strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def redis(self, label, x, y, size=54):
        # Official Redis logo shape from the draw.io "mscae" / "cisco" set is not stable; use the AWS ElastiCache icon.
        return self.aws("elasticache_for_redis", label, x, y, AWS_DB, size)

    def group(self, label, x, y, w, h, color, dashed=True):
        return self.add(
            f"rounded=1;arcSize=3;html=1;fillColor=none;{'dashed=1;' if dashed else ''}strokeColor={color};strokeWidth=2;"
            f"verticalAlign=top;align=left;spacingLeft=10;spacingTop=4;fontStyle=1;fontColor={color};fontSize=12;",
            label,
            x,
            y,
            w,
            h,
        )

    def aws_group(self, kind, label, x, y, w, h, stroke, dashed=False):
        icons = {
            "cloud": "group_aws_cloud_alt",
            "region": "group_region",
            "vpc": "group_vpc2",
            "public": "group_security_group",
            "private": "group_security_group",
            "az": None,
        }
        icon = icons.get(kind)
        style = (
            f"points=[];outlineConnect=0;html=1;whiteSpace=wrap;fontSize=12;fontStyle=1;container=1;collapsible=0;"
            f"recursiveResize=0;shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.{icon};strokeColor={stroke};fillColor=none;"
            f"verticalAlign=top;align=left;spacingLeft=30;fontColor={stroke};{'dashed=1;' if dashed else 'dashed=0;'}"
            if icon
            else f"rounded=0;html=1;fillColor=none;dashed=1;strokeColor={stroke};verticalAlign=top;align=center;fontColor={stroke};fontSize=12;fontStyle=1;"
        )
        return self.add(style, label, x, y, w, h)

    def azi(self, path, label, x, y, size=54):
        """Official Azure architecture icon from draw.io's azure2 set (Entra ID: the classic Azure AD stencil)."""
        if path == "identity/Entra_ID":
            return self.add(
                "shape=mxgraph.azure.azure_active_directory;html=1;fillColor=#0078D4;strokeColor=none;verticalLabelPosition=bottom;verticalAlign=top;align=center;fontSize=11;",
                label,
                x,
                y,
                size,
                size,
            )
        return self.add(
            f"image;aspect=fixed;html=1;points=[];align=center;fontSize=11;image=img/lib/azure2/{path}.svg;"
            "verticalLabelPosition=bottom;verticalAlign=top;labelBackgroundColor=#FFFFFF;",
            label,
            x,
            y,
            size,
            size,
        )

    def aws(self, res, label, x, y, color, size=54):
        return self.add(
            f"sketch=0;outlineConnect=0;fontColor=#232F3E;gradientColor=none;fillColor={color};strokeColor=#ffffff;dashed=0;"
            f"verticalLabelPosition=bottom;verticalAlign=top;align=center;html=1;fontSize=11;fontStyle=0;aspect=fixed;"
            f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{res};labelBackgroundColor=#FFFFFF;",
            label,
            x,
            y,
            size,
            size,
        )

    def person(self, label, x, y):
        return self.add(
            "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;outlineConnect=0;fontSize=12;"
            "strokeColor=#343A40;fillColor=#FFFFFF;",
            label,
            x,
            y,
            30,
            56,
        )

    def arrow(self, s, t, label="", color=GREY, dashed=False, points=None, both=False):
        return self.add(
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor={color};strokeWidth=1.5;"
            f"fontSize=10;labelBackgroundColor=#FFFFFF;{'dashed=1;' if dashed else ''}{'startArrow=block;startFill=1;' if both else ''}",
            label,
            edge=True,
            src=s,
            tgt=t,
            points=points,
        )

    def line(self, s, t, label=""):
        return self.add(
            f"endArrow=none;html=1;strokeColor={GREY};fontSize=10;labelBackgroundColor=#FFFFFF;",
            label,
            edge=True,
            src=s,
            tgt=t,
        )

    def text(self, label, x, y, w=300, h=24, size=11, bold=False, color="#212529", align="left"):
        return self.add(
            f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=middle;fontSize={size};fontColor={color};"
            f"{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def legend(self, x, y):
        self.text("Legend", x, y, 120, 20, 12, True)
        for i, (c, t) in enumerate(
            [
                (OURS, "Built in this repo"),
                (EXT, "Outside system / user tool"),
                (DATA, "Data store / queue / cache"),
                (INFRA, "Hosting / CI / network"),
                (RED, "Failure path"),
            ]
        ):
            self.add(
                f"rounded=1;html=1;fillColor={FILL[c]};strokeColor={c};strokeWidth=1.5;", "", x, y + 26 + i * 22, 16, 14
            )
            self.text(t, x + 24, y + 21 + i * 22, 190, 22, 11)

    def table(self, title, fields, x, y, color=DATA, w=240):
        h = 26 + 16 * len(fields)
        cid = self.add(
            f"swimlane;fontStyle=1;startSize=26;fillColor={FILL.get(color, '#fff')};strokeColor={color};html=1;fontSize=12;",
            title,
            x,
            y,
            w,
            h,
        )
        self.add(
            "text;html=1;align=left;verticalAlign=top;spacingLeft=6;fontSize=10;whiteSpace=wrap;",
            "<br>".join(fields),
            0,
            26,
            w,
            h - 26,
            parent=cid,
        )
        return cid

    def az(self, path, label, x, y, size=50):
        return self.add(
            f"image;aspect=fixed;html=1;points=[];align=center;fontSize=11;image=img/lib/azure2/{path}.svg;"
            "verticalLabelPosition=bottom;verticalAlign=top;labelBackgroundColor=#FFFFFF;",
            label,
            x,
            y,
            size,
            size,
        )

    def phone(self, label, x, y, color=OURS):
        return self.add(
            f"shape=mxgraph.android.phone2;strokeWidth=2;html=1;fillColor={FILL[color]};strokeColor={color};"
            "verticalLabelPosition=bottom;verticalAlign=top;fontSize=11;whiteSpace=wrap;",
            label,
            x,
            y,
            50,
            90,
        )

    def state(self, label, x, y, color=OURS, w=150, h=50):
        return self.add(
            f"rounded=1;arcSize=30;html=1;whiteSpace=wrap;fillColor={FILL[color]};strokeColor={color};fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def dot(self, x, y):
        return self.add("ellipse;html=1;fillColor=#212529;strokeColor=none;", "", x, y, 20, 20)

    def xml(self):
        edges = [c for c in self.cells if 'edge="1"' in c]
        others = [c for c in self.cells if 'edge="1"' not in c]
        body = '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(edges + others)
        return (
            f'<diagram id="{self.key}" name="{escape(self.name)}"><mxGraphModel dx="{self.w}" dy="{self.h}" grid="1" gridSize="10" '
            f'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{self.w}" '
            f'pageHeight="{self.h}" math="0" shadow="0"><root>{body}</root></mxGraphModel></diagram>'
        )


pages = []


def msg(p, xs, a, b, label, y, color="#212529"):
    p.add(
        f"endArrow=block;endFill=1;html=1;strokeColor={color};fontSize=10;labelBackgroundColor=#FFFFFF;verticalAlign=bottom;fontColor={color};",
        label,
        edge=True,
    )
    p.cells[-1] = p.cells[-1].replace(
        '<mxGeometry relative="1" as="geometry"></mxGeometry>',
        f'<mxGeometry relative="1" as="geometry"><mxPoint x="{xs[a]}" y="{y}" as="sourcePoint"/><mxPoint x="{xs[b]}" y="{y}" as="targetPoint"/></mxGeometry>'
        if a != b
        # A call to itself: a short loop to the right of the lifeline.
        else f'<mxGeometry relative="1" as="geometry"><mxPoint x="{xs[a]}" y="{y - 8}" as="sourcePoint"/><mxPoint x="{xs[a]}" y="{y + 8}" as="targetPoint"/>'
        f'<Array as="points"><mxPoint x="{xs[a] + 40}" y="{y - 8}"/><mxPoint x="{xs[a] + 40}" y="{y + 8}"/></Array></mxGeometry>',
    )


def lifelines(p, cols, top=90, gap=270, x0=60, height=780):
    xs = []
    for i, (n, c) in enumerate(cols):
        x = x0 + i * gap
        xs.append(x + 90)
        p.box(f"<b>{n}</b>", x, top, 180, 40, c)
        p.add(
            f"line;strokeWidth=1;direction=south;html=1;dashed=1;strokeColor={GREY};", "", x + 89, top + 40, 2, height
        )
    return xs


# ---------- 1. Context ----------
p = Page("ctx", "1 System context", 1450, 700)
p.title(
    "System context (C4 level 1)",
    "Teams build LLM apps on one private platform; every model call goes through the gateway",
)
t1 = p.person("App team (handbook)", 60, 150)
t2 = p.person("Data science team", 60, 330)
pt = p.person("Platform team", 60, 510)
app = p.box(
    "<b>AI platform</b><br>gateway with token budgets, private Azure OpenAI,<br>AI Search, cost per team",
    420,
    300,
    340,
    110,
    OURS,
)
aoai = p.box("<b>Azure OpenAI</b><br>2 regions, private, Entra only", 900, 160, 280, 60, EXT)
entra = p.box("<b>Entra ID</b><br>app roles = teams", 900, 280, 280, 60, EXT)
ado = p.box("<b>Azure DevOps</b><br>pipeline, self-hosted agents in the VNet", 900, 400, 280, 60, EXT)
p.arrow(t1, app, "Entra token, chat/embeddings")
p.arrow(t2, app, "subscription key or token")
p.arrow(pt, app, "budgets (Terraform), chargeback")
p.arrow(app, aoai, "managed identity")
p.arrow(app, entra, "validate tokens")
p.arrow(ado, app, "plan / apply", dashed=True)
p.legend(1230, 520)
pages.append(p)

# ---------- 2. Containers ----------
p = Page("cnt", "2 Containers", 1500, 820)
p.title("Containers (C4 level 2)", "Azure services in production; the local stack mirrors each one")
rows = [
    (
        "API Management (AI gateway)",
        "app_services/API_Management_Services",
        "validate-azure-ad-token, azure-openai-token-limit,<br>emit-token-metric, backend pool",
        "platform_ai/gateway.py: same contract,<br>Redis Lua budgets, priority backends",
    ),
    (
        "Azure OpenAI x2",
        "ai_machine_learning/Azure_OpenAI",
        "chat + embed deployments, private, keys off",
        "Ollama: qwen3.5:4b, qwen3-embedding:0.6b",
    ),
    (
        "Azure AI Search",
        "app_services/Search_Services",
        "hybrid keyword + vector (RRF)",
        "Postgres pgvector + full-text, RRF k=60",
    ),
    (
        "Container Apps (internal)",
        "other/Worker_Container_App",
        "handbook assistant, managed identity",
        "FastAPI container (platform_ai/rag.py)",
    ),
    ("Entra ID", "identity/Entra_ID", "app roles per team, token audience", "mock-oauth2-server (OIDC, JWKS)"),
    (
        "App Insights + Log Analytics",
        "management_governance/Application_Insights",
        "token metrics per team, quota alert",
        "usage table + /admin/usage, Prometheus",
    ),
]
p.text("<b>Azure (production)</b>", 300, 90, 300, 24, 13)
p.text("<b>Local and CI</b>", 960, 90, 300, 24, 13)
for i, (name, icon, prod, local) in enumerate(rows):
    y = 130 + i * 110
    p.azi(icon, "", 60, y, 48)
    p.box(f"<b>{name}</b><br>{prod}", 140, y - 4, 520, 60, EXT)
    p.box(local, 760, y - 4, 520, 60, OURS)
pages.append(p)

# ---------- 3. Deployment ----------
p = Page("dep", "3 Deployment (Azure)", 1600, 900)
p.title("Deployment (Azure, Terraform)", "One VNet, no public endpoints on data or models; private DNS per service")
rg = p.group("Resource group rg-aiplat-prod (Sweden Central)", 40, 90, 1200, 760, AWS_NET, dashed=False)
vn = p.group("VNet 10.70.0.0/16", 70, 130, 1140, 560, "#0078D4")
p.group("snet-apim /27 (NSG)", 100, 170, 300, 200, INFRA)
p.azi("app_services/API_Management_Services", "API Management v2<br>VNet integration", 220, 220)
p.group("snet-apps /23 (NSG)", 430, 170, 300, 200, INFRA)
p.azi("other/Worker_Container_App", "Container Apps env<br>internal LB", 550, 220)
p.group("snet-private-endpoints /24 (NSG: HTTPS from VNet)", 100, 400, 1080, 260, INFRA)
for i, (icon, label) in enumerate(
    [
        ("ai_machine_learning/Azure_OpenAI", "Azure OpenAI<br>primary"),
        ("ai_machine_learning/Azure_OpenAI", "Azure OpenAI<br>secondary (France)"),
        ("app_services/Search_Services", "AI Search<br>2 replicas"),
        ("security/Key_Vaults", "Key Vault<br>RBAC, purge protection"),
        ("storage/Storage_Accounts", "Storage<br>ZRS, keys off"),
        ("containers/Container_Registries", "ACR Premium<br>quarantine, retention"),
    ]
):
    p.azi(icon, label, 140 + i * 175, 470)
p.azi("identity/Managed_Identities", "user-assigned identity<br>(app)", 780, 220)
p.azi("networking/DNS_Zones", "6 private DNS zones", 960, 220)
p.azi("management_governance/Application_Insights", "App Insights + Log Analytics", 140, 740)
p.box("<b>Consumption budget</b><br>80% forecast, 100% actual", 380, 740, 220, 60, INFRA)
p.azi("management_governance/Monitor", "quota alert (KQL)", 700, 740)
ado = p.box(
    "<b>Azure DevOps</b><br>self-hosted agents in the VNet,<br>workload identity federation,<br>approval on prod",
    1280,
    300,
    280,
    110,
    INFRA,
)
en = p.box("<b>Entra ID</b><br>gateway app: role per team,<br>assignment required", 1280, 480, 280, 90, EXT)
p.arrow(ado, vn, "plan / apply")
pages.append(p)

# ---------- 4. Data flow ----------
p = Page("df", "4 Data flow", 1500, 700)
p.title("Data flow", "A question from the handbook app to an answer and a usage row")
nodes = [
    ("question", EXT),
    ("embed via gateway<br>(team handbook)", OURS),
    ("hybrid search<br>keyword + vector", DATA),
    ("top 4 sections<br>with titles", DATA),
    ("chat via gateway<br>max_tokens 200", OURS),
    ("answer with [doc]<br>citations", EXT),
    ("token reservation<br>then settle", DATA),
    ("usage row<br>tokens, cost", DATA),
    ("token metric<br>team, deployment", DATA),
]
ids = []
for i, (lbl, c) in enumerate(nodes):
    ids.append(p.box(lbl, 40 + (i % 5) * 285, 140 if i < 5 else 380, 200, 70, c))
for a, b, lbl in [
    (0, 1, ""),
    (1, 2, "vector"),
    (2, 3, "RRF"),
    (3, 4, "excerpts"),
    (4, 5, ""),
    (4, 6, "budget"),
    (6, 7, "async batch"),
    (6, 8, "APIM metric"),
]:
    p.arrow(ids[a], ids[b], lbl)
pages.append(p)

# ---------- 5. Sequence ----------
p = Page("seq", "5 Sequence: a call through the gateway", 1600, 900)
p.title("Sequence: one chat call, with the failure paths (red)", "")
cols = [
    ("App (managed identity)", EXT),
    ("Entra ID", EXT),
    ("Gateway (APIM)", OURS),
    ("Redis / quota store", DATA),
    ("Azure OpenAI primary", EXT),
    ("Azure OpenAI secondary", EXT),
]
xs = lifelines(p, cols, gap=250, height=780)
y = 160
for a, b, t, c in [
    (0, 1, "token for api://ai-gateway (app role: handbook)", "#212529"),
    (0, 2, "POST /openai/deployments/chat/chat/completions", "#212529"),
    (2, 2, "validate token: audience, issuer, role", "#212529"),
    (2, 0, "wrong audience or no role: 401 / 403", RED),
    (2, 3, "reserve prompt estimate + max_tokens (atomic)", "#212529"),
    (3, 2, "over tokens/min: 429 Retry-After; over month: 403", RED),
    (2, 4, "forward (managed identity)", "#212529"),
    (4, 2, "429 busy: circuit breaker counts it", RED),
    (2, 5, "retry on the next pool member", "#212529"),
    (5, 2, "200 + usage", "#212529"),
    (2, 3, "settle to real usage", "#212529"),
    (2, 0, "answer + x-ratelimit-remaining-tokens", "#212529"),
    (2, 2, "emit token metric (team, deployment)", "#212529"),
]:
    msg(p, xs, a, b, t, y, c)
    y += 48
pages.append(p)

# ---------- 6. Use cases ----------
p = Page("uc", "6 Use cases", 1300, 700)
p.title("Use cases", "")
p.group("AI platform", 330, 90, 620, 560, OURS, dashed=False)
u1 = p.person("App team", 120, 170)
u2 = p.person("Employee", 120, 420)
u3 = p.person("Platform team", 1080, 300)
ucs = [
    "Call chat / embeddings within budget",
    "Get a team key or app role",
    "Ask the handbook assistant",
    "Set team budgets (pull request)",
    "See chargeback per team",
    "Get alerted at 80% of quota",
    "Deploy through the pipeline",
]
uid = [
    p.add(
        "ellipse;html=1;whiteSpace=wrap;fillColor=#E7F5FF;strokeColor=#1971C2;fontSize=11;",
        t,
        470,
        120 + i * 72,
        300,
        50,
    )
    for i, t in enumerate(ucs)
]
for a, i in [(u1, 0), (u1, 1), (u2, 2), (u3, 3), (u3, 4), (u3, 5), (u3, 6)]:
    p.line(a, uid[i])
pages.append(p)

# ---------- 7. Modules ----------
p = Page("mod", "7 Modules", 1500, 760)
p.title("Modules", "Python package, APIM policy, Terraform")
groups = [
    (
        "platform_ai (Python)",
        [
            "gateway: auth, budgets, pool, usage",
            "budget: Redis Lua reserve/settle",
            "rag: ingest, ask, citations",
            "search: AI Search or pgvector",
            "config",
        ],
    ),
    ("apim/", ["openai-api-policy.xml.tftpl<br>(rendered per team)"]),
    (
        "deploy/terraform",
        [
            "network: VNet, NSGs, DNS, endpoints",
            "ai: OpenAI x2, Search, KV, Storage, ACR",
            "apim: backends, pool (azapi), API",
            "identity: Entra app roles",
            "apps, monitoring, budget",
        ],
    ),
    ("scripts / tests", ["make_corpus, eval_rag", "load_gateway, fake_backend", "seed", "tests: budget, live gateway"]),
]
for gi, (title, items) in enumerate(groups):
    x = 40 + gi * 360
    p.group(title, x, 100, 340, 120 + 70 * len(items), OURS)
    for i, it in enumerate(items):
        p.box(it, x + 20, 150 + i * 70, 300, 50, OURS)
pages.append(p)

# ---------- 8. ERD ----------
p = Page("erd", "8 ERD", 1400, 640)
p.title(
    "Data model (local gateway and search)",
    "In Azure: APIM products and subscriptions, App Insights metrics, AI Search index",
)
t1 = p.table(
    "teams", ["id PK", "name", "tpm_limit CHECK > 0", "monthly_quota CHECK > 0", "deployments text[]"], 60, 120
)
t2 = p.table("api_keys", ["key_hash PK (sha256)", "team_id FK", "created_at"], 60, 360)
t3 = p.table(
    "usage",
    [
        "id PK",
        "team_id FK",
        "deployment",
        "prompt_tokens, completion_tokens",
        "cost_usd numeric(14,6)",
        "status, backend, latency_ms",
        "index (team_id, at)",
    ],
    420,
    120,
    w=280,
)
t4 = p.table(
    "chunks (search)",
    ["id PK", "doc, title, text", "embedding vector(1024), HNSW", "tsv generated, GIN"],
    780,
    120,
    w=280,
)
t5 = p.table("Redis keys", ["tpm:{team}:{minute} (TTL 120 s)", "quota:{team}:{yyyymm} (TTL 40 d)"], 780, 360, w=280)
p.arrow(t2, t1, "n:1")
p.arrow(t3, t1, "n:1")
pages.append(p)

# ---------- 9. State machines ----------
p = Page("sm", "9 State machines", 1400, 640)
p.title("A call's budget decision (top) and a backend's circuit (bottom)", "")
d0 = p.dot(40, 165)
r = p.state("reserve estimate", 100, 150, OURS)
ok = p.state("forwarded", 360, 90, DATA)
lim = p.state("429 (tokens/min)", 360, 200, RED)
q = p.state("403 (monthly quota)", 360, 300, RED)
st = p.state("settled to real usage", 640, 90, DATA)
p.arrow(d0, r, "call")
p.arrow(r, ok, "fits both")
p.arrow(r, lim, "minute full")
p.arrow(r, q, "month full")
p.arrow(ok, st, "usage known")
e0 = p.dot(40, 475)
cl = p.state("closed (in pool)", 100, 460, DATA)
op = p.state("open (skipped 1 min)", 400, 460, RED)
p.arrow(e0, cl, "")
p.arrow(cl, op, "3 x 429/5xx in 1 min")
p.arrow(op, cl, "trip duration over", dashed=True, points=[(475, 430), (175, 430)])
pages.append(p)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(
    '<mxfile host="generate_diagrams.py">' + "".join(pg.xml() for pg in pages) + "</mxfile>\n", encoding="utf-8"
)
print(f"{OUT}: {len(pages)} pages")
