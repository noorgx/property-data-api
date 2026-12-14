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
            self.add("text;html=1;fontSize=12;fontColor=#495057;align=left;verticalAlign=middle;", sub, 40, 46, 1300, 22)

    def box(self, label, x, y, w, h, color, bold=False, size=12):
        return self.add(
            f"rounded=1;arcSize=8;html=1;whiteSpace=wrap;fillColor={FILL.get(color, '#FFFFFF')};strokeColor={color};"
            f"strokeWidth=1.5;fontSize={size};{'fontStyle=1;' if bold else ''}",
            label, x, y, w, h,
        )

    def db(self, label, x, y, w=120, h=74, color=DATA):
        return self.add(
            f"shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=10;html=1;whiteSpace=wrap;fillColor={FILL[color]};"
            f"strokeColor={color};strokeWidth=1.5;fontSize=11;",
            label, x, y, w, h,
        )

    def queue(self, label, x, y, w=150, h=48):
        return self.add(
            f"shape=mxgraph.basic.layered_rect;dx=8;html=1;whiteSpace=wrap;fillColor={FILL[DATA]};strokeColor={DATA};"
            "strokeWidth=1.5;fontSize=11;",
            label, x, y, w, h,
        )

    def redis(self, label, x, y, size=54):
        # Official Redis logo shape from the draw.io "mscae" / "cisco" set is not stable; use the AWS ElastiCache icon.
        return self.aws("elasticache_for_redis", label, x, y, AWS_DB, size)

    def group(self, label, x, y, w, h, color, dashed=True):
        return self.add(
            f"rounded=1;arcSize=3;html=1;fillColor=none;{'dashed=1;' if dashed else ''}strokeColor={color};strokeWidth=2;"
            f"verticalAlign=top;align=left;spacingLeft=10;spacingTop=4;fontStyle=1;fontColor={color};fontSize=12;",
            label, x, y, w, h,
        )

    def aws_group(self, kind, label, x, y, w, h, stroke, dashed=False):
        icons = {"cloud": "group_aws_cloud_alt", "region": "group_region", "vpc": "group_vpc2",
                 "public": "group_security_group", "private": "group_security_group", "az": None}
        icon = icons.get(kind)
        style = (
            f"points=[];outlineConnect=0;html=1;whiteSpace=wrap;fontSize=12;fontStyle=1;container=1;collapsible=0;"
            f"recursiveResize=0;shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.{icon};strokeColor={stroke};fillColor=none;"
            f"verticalAlign=top;align=left;spacingLeft=30;fontColor={stroke};{'dashed=1;' if dashed else 'dashed=0;'}"
            if icon else
            f"rounded=0;html=1;fillColor=none;dashed=1;strokeColor={stroke};verticalAlign=top;align=center;fontColor={stroke};fontSize=12;fontStyle=1;"
        )
        return self.add(style, label, x, y, w, h)

    def aws(self, res, label, x, y, color, size=54):
        return self.add(
            f"sketch=0;outlineConnect=0;fontColor=#232F3E;gradientColor=none;fillColor={color};strokeColor=#ffffff;dashed=0;"
            f"verticalLabelPosition=bottom;verticalAlign=top;align=center;html=1;fontSize=11;fontStyle=0;aspect=fixed;"
            f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{res};labelBackgroundColor=#FFFFFF;",
            label, x, y, size, size,
        )

    def person(self, label, x, y):
        return self.add(
            "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;outlineConnect=0;fontSize=12;"
            "strokeColor=#343A40;fillColor=#FFFFFF;",
            label, x, y, 30, 56,
        )

    def arrow(self, s, t, label="", color=GREY, dashed=False, points=None, both=False):
        return self.add(
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor={color};strokeWidth=1.5;"
            f"fontSize=10;labelBackgroundColor=#FFFFFF;{'dashed=1;' if dashed else ''}{'startArrow=block;startFill=1;' if both else ''}",
            label, edge=True, src=s, tgt=t, points=points,
        )

    def line(self, s, t, label=""):
        return self.add(f"endArrow=none;html=1;strokeColor={GREY};fontSize=10;labelBackgroundColor=#FFFFFF;", label, edge=True, src=s, tgt=t)

    def text(self, label, x, y, w=300, h=24, size=11, bold=False, color="#212529", align="left"):
        return self.add(
            f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=middle;fontSize={size};fontColor={color};"
            f"{'fontStyle=1;' if bold else ''}",
            label, x, y, w, h,
        )

    def legend(self, x, y):
        self.text("Legend", x, y, 120, 20, 12, True)
        for i, (c, t) in enumerate([(OURS, "Built in this repo"), (EXT, "Outside system / user tool"),
                                    (DATA, "Data store / queue / cache"), (INFRA, "Hosting / CI / network"),
                                    (RED, "Failure path")]):
            self.add(f"rounded=1;html=1;fillColor={FILL[c]};strokeColor={c};strokeWidth=1.5;", "", x, y + 26 + i * 22, 16, 14)
            self.text(t, x + 24, y + 21 + i * 22, 190, 22, 11)

    def table(self, title, fields, x, y, color=DATA, w=240):
        h = 26 + 16 * len(fields)
        cid = self.add(
            f"swimlane;fontStyle=1;startSize=26;fillColor={FILL.get(color, '#fff')};strokeColor={color};html=1;fontSize=12;",
            title, x, y, w, h,
        )
        self.add("text;html=1;align=left;verticalAlign=top;spacingLeft=6;fontSize=10;whiteSpace=wrap;",
                 "<br>".join(fields), 0, 26, w, h - 26, parent=cid)
        return cid

    def az(self, path, label, x, y, size=50):
        return self.add(
            f"image;aspect=fixed;html=1;points=[];align=center;fontSize=11;image=img/lib/azure2/{path}.svg;"
            "verticalLabelPosition=bottom;verticalAlign=top;labelBackgroundColor=#FFFFFF;",
            label, x, y, size, size,
        )

    def phone(self, label, x, y, color=OURS):
        return self.add(
            f"shape=mxgraph.android.phone2;strokeWidth=2;html=1;fillColor={FILL[color]};strokeColor={color};"
            "verticalLabelPosition=bottom;verticalAlign=top;fontSize=11;whiteSpace=wrap;",
            label, x, y, 50, 90,
        )

    def state(self, label, x, y, color=OURS, w=150, h=50):
        return self.add(
            f"rounded=1;arcSize=30;html=1;whiteSpace=wrap;fillColor={FILL[color]};strokeColor={color};fontSize=11;",
            label, x, y, w, h,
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
    p.add(f"endArrow=block;endFill=1;html=1;strokeColor={color};fontSize=10;labelBackgroundColor=#FFFFFF;fontColor={color};", label, edge=True)
    p.cells[-1] = p.cells[-1].replace('<mxGeometry relative="1" as="geometry"></mxGeometry>',
        f'<mxGeometry relative="1" as="geometry"><mxPoint x="{xs[a]}" y="{y}" as="sourcePoint"/><mxPoint x="{xs[b]}" y="{y}" as="targetPoint"/></mxGeometry>')


def lifelines(p, cols, top=90, gap=270, x0=60, height=780):
    xs = []
    for i, (n, c) in enumerate(cols):
        x = x0 + i * gap
        xs.append(x + 90)
        p.box(f"<b>{n}</b>", x, top, 180, 40, c)
        p.add(f"line;strokeWidth=1;direction=south;html=1;dashed=1;strokeColor={GREY};", "", x + 89, top + 40, 2, height)
    return xs


# ---------- 1. Context ----------
p = Page("ctx", "1 System context", 1400, 700)
p.title("System context (C4 level 1)", "UK property sales data sold as an API, webhooks and daily files")
dev = p.person("Developer / customer app", 60, 250)
op = p.person("Operator", 60, 470)
sysb = p.box("<b>Property Data API</b><br>Airflow + dbt pipeline,<br>FastAPI, webhooks, feeds", 330, 280, 300, 100, OURS)
lr = p.box("<b>HM Land Registry</b><br>Price Paid monthly file (A/C/D)", 760, 120, 280, 60, EXT)
gov = p.box("<b>GOV.UK APIs</b><br>search + content: newest HPI file", 760, 250, 280, 60, EXT)
hpi = p.box("<b>UK HPI</b> full file (CSV)", 760, 380, 280, 50, EXT)
hook = p.box("<b>Customer webhook endpoints</b><br>signed events", 760, 500, 280, 60, EXT)
p.arrow(dev, sysb, "REST (X-API-Key)")
p.arrow(op, sysb, "Airflow UI, admin keys")
p.arrow(sysb, lr, "conditional GET")
p.arrow(sysb, gov, "discover")
p.arrow(sysb, hpi, "conditional GET")
p.arrow(sysb, hook, "POST events", dashed=True)
p.legend(1110, 420)
pages.append(p)

# ---------- 2. Containers ----------
p = Page("cnt", "2 Containers", 1600, 860)
p.title("Containers (C4 level 2)", "docker compose locally and in CI; ECS Fargate in AWS")
p.group("Pipeline", 40, 90, 460, 720, OURS)
af = p.box("<b>Airflow 3.4</b> (LocalExecutor)<br>DAG property_data, daily 06:00", 70, 130, 400, 60, OURS)
ing = p.box("<b>propdata.pipeline</b><br>discover, fetch (ETag), land, MERGE", 70, 230, 400, 60, OURS)
dbt = p.box("<b>dbt 1.12</b> (own venv)<br>staging views, incremental fct_sales, tests", 70, 330, 400, 60, OURS)
pub = p.box("<b>publish</b><br>feeds CSV + XLSX, outbox fan-out, data version", 70, 430, 400, 60, OURS)
s3 = p.db("S3 (MinIO locally)<br>landing/ raw files<br>feeds/ daily files", 160, 560, 220, 110)
p.group("Serving", 560, 90, 560, 720, OURS)
api = p.box("<b>FastAPI</b> (uvicorn x2)<br>keys, limits, cache, ETag, problem+json", 600, 130, 480, 60, OURS)
pg = p.db("Postgres 17<br>raw, ops, api, staging, marts", 640, 250, 220, 110)
rd = p.redis("Redis 8<br>rate limits, quotas,<br>response cache", 950, 265, 64)
wk = p.box("<b>Webhook workers</b> x2<br>SKIP LOCKED, Standard Webhooks, backoff, DLQ", 600, 450, 480, 60, OURS)
portal = p.box("<b>Developer portal</b> (Tabler, served by the API)<br>usage, webhooks, feeds", 600, 600, 480, 50, OURS)
src = p.box("<b>Land Registry, GOV.UK</b>", 1200, 230, 260, 50, EXT)
cust = p.box("<b>Customers</b><br>apps, webhook receivers", 1200, 130, 260, 60, EXT)
for a, b in [(af, ing), (ing, dbt), (dbt, pub)]:
    p.arrow(a, b, "")
p.arrow(ing, src, "HTTPS", points=[(530, 260), (530, 70), (1330, 70)])
p.arrow(ing, s3, "", points=[(90, 615)])
p.arrow(pub, s3, "")
p.arrow(ing, pg, "MERGE", points=[(540, 270), (540, 305)])
p.arrow(api, pg, "")
p.arrow(api, rd, "")
p.arrow(wk, pg, "outbox", dashed=True)
p.arrow(cust, api, "REST", points=[(1330, 160)])
p.arrow(wk, cust, "signed POST", dashed=True, points=[(1150, 480), (1150, 190)])
p.legend(1200, 600)
pages.append(p)

# ---------- 3. Deployment ----------
p = Page("dep", "3 Deployment", 1600, 820)
p.title("Deployment: AWS (Terraform, validated in CI, not applied)")
cloud = p.aws_group("cloud", "AWS eu-west-2", 40, 90, 1100, 690, "#232F3E")
vpc = p.aws_group("vpc", "VPC 10.40.0.0/16", 70, 140, 1040, 620, "#8C4FFF")
p.group("public subnets (2 AZ)", 100, 180, 980, 120, INFRA)
p.aws("application_load_balancer", "ALB :443", 140, 210, AWS_NET)
p.aws("nat_gateway", "NAT", 330, 210, AWS_NET)
p.group("private subnets (2 AZ)", 100, 330, 980, 200, INFRA)
p.aws("fargate", "ECS Fargate ARM64<br>api 2-10 (CPU 60%)", 140, 380, AWS_COMPUTE)
p.aws("fargate", "workers x2", 360, 380, AWS_COMPUTE)
p.aws("fargate", "Airflow standalone", 560, 380, AWS_COMPUTE)
p.aws("elasticache_for_redis", "ElastiCache Valkey<br>2 nodes, TLS", 800, 380, AWS_DB)
p.group("database subnets (2 AZ)", 100, 560, 980, 170, INFRA)
p.aws("rds", "RDS Postgres 17<br>Multi-AZ, managed secret", 140, 600, AWS_DB)
p.aws("s3", "S3 versioned<br>landing -> IA 30 d<br>feeds expire 90 d", 1180, 300, AWS_STORAGE)
p.aws("ecr", "ECR (scan on push)", 1180, 460, AWS_COMPUTE)
p.aws("cloudwatch", "CloudWatch logs<br>Container Insights", 1180, 600, AWS_MGMT)
p.group("GitHub Actions", 1300, 90, 280, 340, INFRA)
for i, t in enumerate(["ruff, unit tests", "OpenAPI contract check", "terraform validate", "compose: 3 DAG runs + e2e", "k6 SLO gate", "weekly live-source check"]):
    p.box(t, 1320, 130 + i * 48, 240, 36, INFRA)
pages.append(p)

# ---------- 4. Data flow ----------
p = Page("df", "4 Data flow", 1650, 640)
p.title("Data flow: published file to customer")
a = p.box("discover<br>GOV.UK search -> page -> CSV link", 40, 140, 220, 70, OURS)
b = p.box("fetch<br>If-None-Match / sha256", 310, 140, 200, 70, OURS)
skip = p.box("unchanged: skipped_unchanged,<br>DAG short-circuits", 310, 300, 200, 60, RED)
c = p.db("S3 landing/<br>exact bytes", 560, 130, 150, 90)
d = p.box("MERGE A/C/D<br>skip identical rows", 760, 140, 200, 70, OURS)
cl = p.db("raw.* +<br>api.change_log", 1000, 130, 160, 90)
e = p.box("dbt build<br>tests gate publish", 1200, 140, 180, 70, OURS)
f = p.db("marts.*", 1430, 130, 140, 90)
g = p.box("publish: feeds, outbox,<br>data_version + 1", 1000, 330, 230, 60, OURS)
h = p.box("API: cache keyed by version", 1300, 330, 260, 60, OURS)
i = p.box("workers -> customer webhooks", 1000, 470, 260, 60, OURS)
for x, y, l in [(a, b, ""), (b, c, "new"), (c, d, ""), (d, cl, "changes"), (cl, e, ""), (e, f, "")]:
    p.arrow(x, y, l)
p.arrow(b, skip, "304 / same hash", color=RED)
p.arrow(f, g, "", points=[(1500, 360)])
p.arrow(g, h, "")
p.arrow(g, i, "")
p.legend(60, 430)
pages.append(p)

# ---------- 5. Sequence ----------
p = Page("seq", "5 Sequence", 1700, 960)
p.title("Sequence: daily run and a webhook", "Normal path in black, failure paths in red")
xs = lifelines(p, [("Airflow", OURS), ("Sources", EXT), ("Postgres", DATA), ("S3", DATA), ("Worker", OURS), ("Customer", EXT)], height=800)
msg(p, xs, 0, 1, "GET search + content -> HPI link", 160)
msg(p, xs, 0, 1, "GET file (If-None-Match)", 200)
msg(p, xs, 1, 0, "200 + ETag", 235)
msg(p, xs, 0, 3, "put landing/<sha>.csv", 275)
msg(p, xs, 0, 2, "COPY tmp; MERGE; change_log", 315)
msg(p, xs, 0, 2, "dbt build (tests)", 355)
msg(p, xs, 0, 3, "feeds/<day>/changes.csv, .xlsx", 395)
msg(p, xs, 0, 2, "outbox rows; data_version + 1", 435)
msg(p, xs, 4, 2, "claim FOR UPDATE SKIP LOCKED", 480)
msg(p, xs, 4, 5, "POST, webhook-signature v1", 520)
msg(p, xs, 5, 4, "2xx -> delivered", 555)
p.add(f"rounded=1;arcSize=4;html=1;whiteSpace=wrap;fillColor=none;strokeColor={RED};strokeWidth=1.5;fontSize=12;align=left;verticalAlign=top;spacingLeft=12;spacingTop=6;",
      "<b>alt: failure paths</b>", 40, 590, 1640, 350)
msg(p, xs, 1, 0, "304 Not Modified -> skipped_unchanged, short-circuit", 635, RED)
msg(p, xs, 2, 0, "dbt test fails -> task fails, no publish", 680, RED)
msg(p, xs, 5, 4, "503 / timeout", 730, RED)
msg(p, xs, 4, 2, "attempts + 1, next = base x 2^n (+-20%)", 770, RED)
msg(p, xs, 4, 2, "6th failure -> status dead (DLQ)", 820, RED)
msg(p, xs, 5, 4, "replay: POST .../retry, same event id", 870, RED)
pages.append(p)

# ---------- 6. Use cases ----------
p = Page("uc", "6 Use cases", 1400, 700)
p.title("Use cases")
dv = p.person("Developer", 80, 240)
opr = p.person("Operator", 1250, 300)
p.group("Property Data API", 260, 90, 900, 570, OURS)
items = [("Search sales by district, postcode, type, price", 290, 120), ("Get monthly district stats", 290, 200),
         ("Get house price index by area", 290, 280), ("Download daily CSV / Excel feeds", 290, 360),
         ("Subscribe to webhooks (district filter)", 290, 440), ("See usage, deliveries, replay dead", 290, 520),
         ("Issue keys and plans", 740, 200), ("Watch and rerun the DAG", 740, 300), ("Check data tests", 740, 400)]
els = [p.add(f"ellipse;html=1;whiteSpace=wrap;fillColor={FILL[OURS]};strokeColor={OURS};fontSize=11;", t, x, y, 380, 56) for t, x, y in items]
for k in range(6):
    p.line(dv, els[k])
for k in range(6, 9):
    p.line(opr, els[k])
pages.append(p)

# ---------- 7. Modules ----------
p = Page("mod", "7 Modules", 1500, 760)
p.title("Modules")
m = [("src/propdata/sources.py", ["discover_hpi_url, fetch (conditional)"]), ("src/propdata/landing.py", ["S3 land, feeds, presign"]),
     ("src/propdata/load.py", ["COPY + MERGE (PPD), upsert (HPI)"]), ("src/propdata/pipeline.py", ["ingest, publish, queue_webhooks"]),
     ("dags/property_data.py", ["TaskFlow DAG, short circuit, dbt"]), ("transform/ (dbt)", ["staging, marts, 17 tests"])]
for k, (t, f) in enumerate(m):
    p.table(t, f, 60, 110 + k * 100, OURS if k < 5 else DATA, 340)
n = [("src/propdata/api/main.py", ["routes, auth, cache, problem+json"]), ("src/propdata/api/limits.py", ["Lua rate limit + quota"]),
     ("src/propdata/api/schemas.py", ["DTOs = OpenAPI contract"]), ("src/propdata/webhooks/", ["signing (Standard Webhooks), worker"]),
     ("contracts/", ["openapi.json (CI-checked), asyncapi.yaml"]), ("infra/terraform", ["VPC, RDS, Valkey, S3, ECS, ALB"])]
for k, (t, f) in enumerate(n):
    p.table(t, f, 470, 110 + k * 100, OURS if k < 4 else INFRA, 340)
p.table("tests", ["unit: signing (spec vector), limits,", "sources, backoff", "integration: 3 DAG runs, API, cache,", "limits, feeds, webhooks + DLQ", "loadtest/api.js (k6)"], 880, 110, INFRA, 320)
pages.append(p)

# ---------- 8. ERD ----------
p = Page("erd", "8 ERD", 1650, 820)
p.title("Database")
pp = p.table("raw.price_paid", ["<b>transaction_id</b>", "price, transfer_date, postcode", "property_type, new_build, tenure", "address parts, district, county",
                                "ppd_category, is_deleted", "loaded_run, updated_at"], 60, 110, DATA, 280)
hp = p.table("raw.hpi", ["<b>area_code, month</b>", "region_name, average_price", "hpi_index, change_12m_pct, sales_volume"], 60, 340, DATA, 280)
ir = p.table("ops.ingest_runs", ["<b>id</b>", "source, url, etag, sha256", "landing_key, rows_in", "inserted, updated, deleted, unchanged", "status"], 400, 110, INFRA, 280)
dvt = p.table("ops.data_version", ["version, published_at"], 400, 330, INFRA, 280)
cl = p.table("api.change_log", ["<b>id</b>", "<i>run_id</i>, transaction_id", "op (created|updated|deleted)", "district"], 740, 110, OURS, 280)
ak = p.table("api.api_keys", ["<b>id</b>", "prefix (unique), key_hash", "name, plan, revoked_at"], 740, 330, OURS, 280)
wh = p.table("api.webhooks", ["<b>id</b> uuid", "<i>key_id</i>, url, secret", "events[], district, active"], 1080, 330, OURS, 280)
wd = p.table("api.webhook_deliveries", ["<b>id</b>", "<i>webhook_id</i>, event_id (unique pair)", "event_type, payload", "status, attempts, next_attempt_at", "last_status, last_error"], 1080, 110, OURS, 300)
fs = p.table("marts.fct_sales (dbt)", ["<b>transaction_id</b>", "labelled columns, outward_code", "standard_price_paid, is_deleted"], 60, 520, DATA, 280)
dm = p.table("marts.district_monthly", ["<b>district, month</b>", "sales, median, mean, by type"], 400, 520, DATA, 280)
rel = f"edgeStyle=entityRelationEdgeStyle;html=1;endArrow=ERmandOne;startArrow=ERzeroToMany;strokeColor={GREY};"
for x, y in [(cl, ir), (wh, ak), (wd, wh)]:
    p.add(rel, edge=True, src=x, tgt=y)
p.arrow(pp, fs, "dbt", dashed=True)
p.arrow(fs, dm, "dbt", dashed=True)
pages.append(p)

# ---------- 9. States ----------
p = Page("st", "9 State machine", 1550, 640)
p.title("State machines: ingest run and webhook delivery")
d1 = p.dot(40, 135)
run = p.state("running", 100, 120, EXT)
ld = p.state("loaded", 400, 50, DATA)
sk = p.state("skipped_unchanged", 400, 130, INFRA, 170)
fl = p.state("failed", 400, 210, RED)
p.arrow(d1, run, "")
p.arrow(run, ld, "new content", points=[(175, 75)])
p.arrow(run, sk, "304 / same sha256")
p.arrow(run, fl, "error (Airflow retries 3x)", points=[(175, 235)])
d2 = p.dot(40, 425)
pe = p.state("pending", 100, 410, EXT)
de = p.state("delivered", 450, 330, DATA)
dd = p.state("dead (DLQ)", 450, 490, RED)
p.arrow(d2, pe, "fan-out")
p.arrow(pe, de, "2xx", points=[(175, 355)])
p.arrow(pe, dd, "6th failure", points=[(175, 515)])
p.arrow(pe, pe, "", points=[(130, 380), (230, 380)])
p.text("non-2xx / timeout: attempts + 1, wait 10 s x 2^n (+-20%)", 260, 420, 400, 22, 11)
p.arrow(dd, pe, "replay (same event id)", dashed=True, points=[(640, 515), (640, 435)])
p.legend(1200, 300)
pages.append(p)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text('<mxfile host="generate_diagrams.py">' + "".join(pg.xml() for pg in pages) + "</mxfile>\n", encoding="utf-8")
print(f"wrote {OUT} ({len(pages)} pages)")
