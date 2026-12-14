// Measures the API, not the limiter: run with an enterprise key (60,000/min). Open model, 150 req/s for 60 s:
// 40% district stats (cacheable), 40% filtered searches from a small set (mostly cache hits),
// 20% searches with a unique price filter (always a cache miss: the Postgres path).
import http from "k6/http";
import { check } from "k6";

const H = { headers: { "X-API-Key": __ENV.KEY } };
const BASE = __ENV.BASE || "http://localhost:8000";
const districts = ["CORNWALL", "LEWISHAM", "BIRMINGHAM", "WILTSHIRE", "NORTH YORKSHIRE", "LEEDS", "MANCHESTER", "COVENTRY"];

export const options = {
  scenarios: {
    reads: { executor: "constant-arrival-rate", rate: Number(__ENV.RATE || 150), timeUnit: "1s", duration: __ENV.DURATION || "60s", preAllocatedVUs: 50, maxVUs: 200 },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{kind:stats}": ["p(95)<150"],
    "http_req_duration{kind:search}": ["p(95)<200"],
    "http_req_duration{kind:miss}": ["p(95)<300"],
  },
};

export default function () {
  const d = encodeURIComponent(districts[Math.floor(Math.random() * districts.length)]);
  const roll = Math.random();
  let r;
  if (roll < 0.4) {
    r = http.get(`${BASE}/v1/districts/${d}/stats?months=120`, { ...H, tags: { kind: "stats" } });
  } else if (roll < 0.8) {
    r = http.get(`${BASE}/v1/sales?district=${d}&max_price=${200000 + Math.floor(Math.random() * 20) * 25000}&limit=50`, { ...H, tags: { kind: "search" } });
  } else {
    r = http.get(`${BASE}/v1/sales?district=${d}&min_price=${Math.floor(Math.random() * 1e9) % 400000}&limit=50`, { ...H, tags: { kind: "miss" } });
  }
  check(r, { "200": (x) => x.status === 200 });
}
