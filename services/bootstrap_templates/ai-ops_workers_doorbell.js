async function extractNormalizedText(response, selector) {
  let extracted = "";

  const rewriter = new HTMLRewriter()
    .on("script, style, noscript, svg, iframe, head", {
      element(el) {
        el.remove();
      },
    })
    .on("*", {
      comments(comment) {
        comment.remove();
      },
    })
    .on(selector, {
      text(chunk) {
        extracted += chunk.text;
      },
    });

  await rewriter.transform(response).arrayBuffer();
  return extracted.replace(/\s+/g, " ").trim();
}

async function checkPage(env) {
  const targetUrl = env.TARGET_URL;
  const selector = (env.TARGET_SELECTOR || "body").trim();

  const res = await fetch(targetUrl, {
    headers: { "User-Agent": "DoorbellMonitor/1.0" },
  });

  if (!res.ok) {
    return { status: "skipped", httpStatus: res.status };
  }

  const normalizedText = await extractNormalizedText(res, selector);
  if (!normalizedText) {
    return { status: "selector_empty", selector };
  }

  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(normalizedText)
  );
  const currentHash = Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");

  const kvKey = `${targetUrl}::${selector}`;
  const previousHash = await env.STATE_KV.get(kvKey);

  if (previousHash !== currentHash) {
    await env.STATE_KV.put(kvKey, currentHash);

    if (previousHash) {
      await fetch(env.WEBHOOK_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event: "page_changed",
          url: targetUrl,
          selector,
          preview: normalizedText.slice(0, 280),
          detected_at: new Date().toISOString(),
        }),
      });
      return {
        status: "changed_webhook_sent",
        selector,
        hash: currentHash,
        preview: normalizedText.slice(0, 140),
      };
    }

    return {
      status: "baseline_saved",
      selector,
      hash: currentHash,
      preview: normalizedText.slice(0, 140),
    };
  }

  return {
    status: "unchanged",
    selector,
    hash: currentHash,
    preview: normalizedText.slice(0, 140),
  };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(checkPage(env));
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.searchParams.get("test") !== "1") {
      return new Response("Doorbell active. Append ?test=1 to run a manual check.", {
        status: 200,
      });
    }
    const result = await checkPage(env);
    return Response.json(result);
  },
};
