// A stand-in for Microsoft Entra ID and Graph, for the end-to-end tests only.
// The app is started with E2E_LOGIN_URL / E2E_GRAPH_URL pointing here (see playwright.config.ts).
//   POST /<tenant>/oauth2/v2.0/token   -> an access token
//   GET  /users                        -> the tenant's people (the firm's 5 accounts + a new joiner)
//   POST /users/<mailbox>/sendMail     -> accepted, and remembered
//   GET  /__sent                       -> what was "sent", for the tests to check
import { createServer } from "node:http";

const PORT = Number(process.env.MOCK_GRAPH_PORT ?? 4010);
const users = [
  { id: "e2e-0001", displayName: "Isha Bhide", mail: "isha.bhide@sahyadri-e2e.onmicrosoft.com", userPrincipalName: "isha.bhide@sahyadri-e2e.onmicrosoft.com",
    accountEnabled: true, jobTitle: "Article Assistant", officeLocation: "Pune", userType: "Member" },
];
const sent = [];

createServer((req, res) => {
  let body = "";
  req.on("data", (c) => (body += c));
  req.on("end", () => {
    const json = (status, data) => { res.writeHead(status, { "content-type": "application/json" }); res.end(JSON.stringify(data)); };
    const url = new URL(req.url, "http://x");
    if (req.method === "POST" && url.pathname.endsWith("/oauth2/v2.0/token")) return json(200, { access_token: "e2e-token", expires_in: 3600 });
    if (req.headers.authorization !== "Bearer e2e-token" && url.pathname !== "/__sent") return json(401, { error: { code: "InvalidAuthenticationToken", message: "No token" } });
    if (req.method === "GET" && url.pathname === "/users") return json(200, { value: users });
    const m = url.pathname.match(/^\/users\/([^/]+)\/sendMail$/);
    if (req.method === "POST" && m) { sent.push({ from: decodeURIComponent(m[1]), ...JSON.parse(body || "{}").message }); res.writeHead(202); return res.end(); }
    if (req.method === "GET" && url.pathname === "/__sent") return json(200, sent);
    json(404, { error: { code: "NotFound", message: url.pathname } });
  });
}).listen(PORT, () => console.log(`mock Graph on ${PORT}`));
