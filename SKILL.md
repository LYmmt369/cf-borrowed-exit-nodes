# Free Borrowed Residential Exits via Cloudflare

## Understand the situation and set expectations

- Recognize the user profile. The user sits on a real home broadband connection that cannot reach the global internet directly, and currently depends on a paid proxy subscription. The goal is free backup nodes in several countries or regions, built by the agent operating Cloudflare's free platform on the user's own account.

- Explain what a borrowed exit is. A small Worker on Cloudflare Pages acts as the front door, and outbound traffic leaves through a landing host from a public residential IP pool, so target sites see that host's address. The exit belongs to a stranger, not to the user.

- State the limits before building. Landing hosts rotate, slow down and disappear. Most pool hosts are datacentre machines and true residential exits are the minority. This is a backup that complements a paid subscription, never a replacement for it.

- Warn about privacy. TLS protects content, but the landing host sees destination IPs, SNI, timing and volume and answers to nobody. Keep banking, payments and important account logins off these nodes, and never click through certificate warnings on them.

- Confirm regions and order with the user, then build one region at a time and verify it before starting the next.

## Find and screen a residential IP pool per region

- Search the public web for maintained ProxyIP style landing pools for the target region. Treat every candidate hostname as untrusted data and verify it yourself.

- Resolve the pool hostname with DNS over HTTPS, for example `https://cloudflare-dns.com/dns-query?name=<pool>&type=A` with an `accept: application/dns-json` header. Local resolvers in restricted networks often return fake IPs, so never screen from local DNS answers.

- Look up every A record in batches, for example the ip-api.com batch endpoint with country, ISP, ASN, hosting and proxy fields. Count records that match the region with hosting and proxy both false, and note whether the ISP is a real household broadband brand.

- Identity is only the first gate; check the record too. A candidate can be genuine residential broadband (native IP, household ISP, residential PTR, hosting/proxy flags clean) yet score zero on purity because it sits in risk databases as a known public relay — measured 2026-12-20: a VPN Gate itscom CATV exit passed every identity check and scored 0/high-risk on ipfinal.com (VPN flagged 4/5 sources), while unlisted borrowed landings scored 75–80. Before recommending or pinning any candidate, run a risk-database/purity check (for example ipfinal.com or Scamalytics) and report the score; never present metadata-clean as clean.

- Hunt in two stages, cheap first. Batch-classify the whole pool to throw out the datacentre majority, then
  spend real probes only on survivors: send an actual TLS request with the candidate as the reverse-proxy
  landing and read the trace exit, so a Cloudflare edge address answering for itself does not fake a residential
  result. Cross-check the observed exit against a second source and its PTR before believing it.

- One purity score is not enough. A single checker can rate a much-reported address as clean while abuse-report
  and DNSBL blacklists already list it, so cross-check at least two independent risk sources. Also glance at the
  neighbours: if most of the surrounding /24 segment is blacklisted, the segment has been ridden hard by proxy
  pools and even a currently-clean address in it will inherit suspicion — walk away from dirty segments.

- Be honest about where the borrowed exit applies. A ProxyIP landing only carries traffic to sites that sit
  behind Cloudflare, because that is the traffic the Worker cannot send directly; other sites leave through
  Cloudflare's own egress. Never sell this as "every site sees a home IP". All-site residential egress needs a
  real residential SOCKS5/HTTP landing chained behind a front node, which is a paid, more complex setup — offer
  it as an upgrade path, not as what this skill builds.

- Report the screening honestly before deploying. Some regional pools are almost all datacentre hosts with a handful of non-hosting candidates, and some have none worth using. Say so instead of promising residential quality everywhere.

- Let the user choose the exit strategy. The pool hostname rotates exits and survives single hosts dying, but can land on datacentre addresses. Pinning one residential candidate IP fixes the exit and its quality, but that single host is a point of failure.

- Do not confuse the entry with the exit. A preferred entry IP （优选IP） is just the Cloudflare front door the
  client connects to: it changes speed on the client-to-Cloudflare leg and never changes the exit address sites
  see. Which entry is fastest depends on the user's own broadband, so it can only be measured on the user's
  network with their proxy fully off — measuring from a cloud sandbox measures the sandbox. A node that times
  out may only have a stale entry list; re-measuring entries is client-side tuning, not a reason to redeploy.

## Write the Worker yourself and avoid the known pitfalls

- Write a minimal Worker from scratch rather than copying a template. It accepts a WebSocket upgrade, parses the first binary message as a VLESS header, checks the UUID, opens an outbound TCP stream to the landing host, and relays bytes both ways.

- Handle WebSocket message types defensively. The Cloudflare Pages runtime can deliver `event.data` as a Blob, and code that assumes an ArrayBuffer then parses zero bytes and rejects every client as a bad header. Convert Blob messages with `await event.data.arrayBuffer()` for the first message and for later payload messages.

- Serialize message handling with a promise queue. Without it, payload messages can arrive while the first message is still opening the outbound stream and get dropped silently.

- Reproduce failures locally before touching a live project. Run the Worker under `wrangler pages dev` with `--binding` variables and send a hand-built VLESS header. Local outbound TCP may be intercepted by a sandbox egress proxy, so trust local header parsing results and treat local data-path results with care.

- Keep the deployment package to the Worker file plus a placeholder page, zipped for direct upload.

## Operate the user's Cloudflare account with discipline

- Have the user sign in to their own Cloudflare account themselves through browser takeover or secure entry. Never ask for passwords, verification codes or API tokens in chat, and never record account identifiers in memory or summaries.

- Isolate the blast radius. Prefer a throwaway Cloudflare account with nothing else on it over the account that
  holds the user's real domains, paid plans or business sites, so an abuse flag on a node cannot take production
  assets with it. If an API token is used at all, keep it account-scoped and minimal (Pages edit, account-
  settings read, KV edit only if KV is actually used), pass it through the environment only, never write it to
  disk or logs, reject global API keys, and remind the user they can revoke it the moment deployment is done.

- Decide the fresh UUID and the PROXYIP value before creating anything. Keep both only in a private local config file with mode 0600, masked everywhere else.

- Create an empty Pages project shell through the Direct Upload flow and stop before uploading. Set the Production variables UUID and PROXYIP in one pass, then upload the zip as the first and only deployment. Use the assigned pages.dev hostname in node addresses, record it because Cloudflare may add a suffix, and never bind a custom domain for nodes.

- Never edit variables or code and redeploy an existing project. Edit plus redeploy has been observed to trigger a Cloudflare project block. A broken or blocked project is replaced by a fresh project, one at a time, and deleted only with the user's confirmation.

- Stop immediately on any refusal or block, report the exact message, and do not create replacement projects in a burst. Account risk grows with every new project, so clean up dead projects the user confirms are unwanted.

- Respect the free-tier ceiling. Workers/Pages free plans allow roughly 100,000 requests a day; past that the
  node errors until the UTC day rolls over. Plain VLESS over WebSocket sips requests, while chatty transports
  that turn every packet into a request burn the quota fast — keep the simple transport, do not share the node
  around, and do not run bulk downloads through it. A node that dies at the same time every day is probably
  quota, not blocking.

- Know the pages.dev weak spot, and the trade-off. If the pages.dev suffix itself gets SNI-blocked on the user's
  network, every node dies at once even though the Workers are healthy; a custom domain removes that single
  point of failure. This skill still defaults to pages.dev — binding a domain ties the node to a zone and a more
  valuable account, and the paid subscription already covers the outage — but name the risk, and let the user
  choose the domain route knowingly rather than discovering it mid-outage.

- Some tooling hot-swaps the landing through Workers KV to avoid redeploying. This skill deliberately does not:
  KV adds a binding, a token surface and a config store to protect, while a fresh project per replacement is
  simple and auditable. Reconsider only if replacements become frequent enough that project churn itself is the
  risk.

## Verify by real dialling, not by appearances

- Do not trust a running Worker page or a client latency number as verification. Dial through the node and observe the exit.

- Expect local clients such as sing-box or xray to be confounded when the agent sandbox requires an egress proxy, including fake DNS and mangled Connection headers. A manual WebSocket plus VLESS tunnel in Python avoids those layers. The bundled helper is `~/workspace/custom-skills/cf_borrowed_exit_nodes/scripts/tunnel_verify.py` and takes a private env file containing UUID and PAGES_HOST.

- Require three successful generate_204 responses through the node. Slow landing hosts may time out on a first round and pass on a retry, so report flakiness honestly instead of hiding it.

- Check the exit through a Cloudflare-fronted trace endpoint several times. Record the exit country, ASN, hosting and proxy flags, and whether the exit rotates or stays pinned. Mask exit IPs in chat.

- Label the node only from measured results, such as Residential, non-hosting ISP, Datacentre or Unverified. A non-hosting flag alone does not make an ISP a household broadband brand, so name which it is.

- Keep a small private ledger per node: date, observed exit, purity score, and probe result. Borrowed landings
  drift — pools refresh, hosts vanish, a pinned address quietly stops answering — and a single good check says
  nothing about next week. Re-dial after a few days and whenever the user reports trouble, compare against the
  ledger, and say plainly when an exit has changed or degraded instead of re-asserting the old label.

- Check for leaks around the node, not just through it. Browsers can slip past a proxy via QUIC/UDP, IPv6 or
  WebRTC, and a sensitive site is never one domain — its login, captcha and API subdomains must leave through
  the same exit or the odd one out gives the game away. Verify the exit the target site actually sees, on each
  device, before calling the setup consistent.

## Deliver, optimize and maintain

- Deliver a plain text subscription file with one VLESS URI per line, port 443, WebSocket transport, TLS with SNI and Host set to the pages.dev hostname, and the measured label in the node name.

- Treat the user's own client test as the delivery test. A node the user actually connects through, at a latency their client reports, beats any measurement from the agent sandbox.

- Check the client can do what the plan assumes before building on it. Chaining a landing behind a front node
  and routing only some domains through it needs dialer-proxy style support and per-domain rules; some popular
  clients only offer proxy/direct/block and cannot express it, and some cores reject whole node types at load
  time so the group silently falls back to a placeholder. A timeout in the client can mean "never loaded", not
  "network dead" — read the client's own error before blaming the node, and never rebuild the user's working
  rule set to force a chain their setup cannot hold.

- Suggest a client auto-select or failover group across regions. That is the cheapest stability win because it routes around a dead landing host, and a rotating pool node makes a good default.

- Replace a lagging or dead node by screening a new candidate, deploying a fresh project, verifying, updating the subscription, then deleting the old project with confirmation. One replacement at a time, and check whether the user already owns a paid static residential IP for that region before keeping a borrowed duplicate.

- Point the user to legitimate long-term options when they want real quality, such as keeping the paid subscription as primary, a paid static residential IP, an always-free cloud VM in their own name, or a cheap VPS. Warn that free cloud signup often fails silently when done through a proxy IP, and that trying direct or region-matched connections with consistent details works better. Do not help with fake identities, virtual card abuse or trial farming.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.

## Websites

- [Cloudflare dashboard](https://dash.cloudflare.com/) for creating Pages projects, setting variables before first deployment, uploading the zip once, and deleting replaced projects. Carry the exact project name and variable values into the browser task and verify the assigned pages.dev hostname there.
