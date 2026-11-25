"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");
const { swaggerRequestInterceptor } = require("../../static/api/swagger.js");

const page = "https://etl.example.invalid/api/docs/";
const csrf = "/api/v1/auth/csrf/";
const token = "a".repeat(64);

test("replaces all case variants of stale CSRF while preserving other headers", async () => {
    let calls = 0;
    const intercept = swaggerRequestInterceptor(page, csrf, async (url, options) => {
        calls++;
        assert.equal(url, new URL(csrf, page).href);
        assert.equal(options.credentials, "same-origin");
        assert.equal(options.redirect, "error");
        assert.equal(options.cache, "no-store");
        return { ok: true, json: async () => ({ csrf_token: calls === 1 ? token : "b".repeat(64) }) };
    });
    const input = {
        url: "/api/v1/auth/login/",
        method: "post",
        headers: { "X-CsrfToken": "old", "x-csrftoken": "older", "Content-Type": "application/json" },
        body: "{}",
    };
    const login = await intercept(input);
    assert.deepEqual(login.headers, {
        accept: "application/json",
        "content-type": "application/json",
        "x-csrftoken": token,
    });
    assert.equal(login.credentials, "same-origin");
    assert.equal(login.redirect, "error");
    assert.equal(login.body, "{}");
    const logout = await intercept({ ...login, url: "/api/v1/auth/logout/" });
    assert.equal(logout.headers["x-csrftoken"], "b".repeat(64));
    assert.equal(calls, 2);
});

test("GET discards CSRF and keeps same-origin credentials without fetching a token", async () => {
    const intercept = swaggerRequestInterceptor(page, csrf, () => assert.fail("unexpected fetch"));
    const request = await intercept({
        url: "/api/schema/?format=json",
        headers: new Headers([["x-CsRfToKeN", "stale"]]),
    });
    assert.deepEqual(request.headers, { accept: "application/json" });
    assert.equal(request.credentials, "same-origin");
    assert.equal(request.redirect, "error");
});

test("external or credential-bearing URLs are rejected before fetching a token", async () => {
    const intercept = swaggerRequestInterceptor(page, csrf, () => assert.fail("unexpected fetch"));
    for (const url of [
        "https://other.example.invalid/api/v1/auth/login/",
        "//other.example.invalid/x",
        "http://etl.example.invalid/x",
        "https://etl.example.invalid:8443/x",
        "https://name:secret@etl.example.invalid/x",
        "https://etl.example.invalid@other.example.invalid/x",
        "data:text/html,external",
        "blob:https://etl.example.invalid/object",
    ]) {
        await assert.rejects(intercept({ url, method: "POST" }), /Destino externo/);
    }
    assert.throws(() => swaggerRequestInterceptor(page, "//other.example.invalid/token"), /CSRF/);
});

test("browser initialization disables persistence, external validation and query configuration", () => {
    const root = { dataset: { schema: "/api/schema/", csrf } };
    let config;
    const browser = {
        URL,
        fetch: () => assert.fail("unexpected fetch"),
        document: { getElementById: () => root },
        window: { location: { href: page } },
        SwaggerUIBundle: (options) => { config = options; },
        get localStorage() { assert.fail("unexpected storage access"); },
    };
    runInNewContext(readFileSync(require.resolve("../../static/api/swagger.js"), "utf8"), browser);
    assert.equal(config.url, "/api/schema/");
    assert.equal(typeof config.requestInterceptor, "function");
    assert.equal(config.persistAuthorization, false);
    assert.equal(config.queryConfigEnabled, false);
    assert.equal(config.validatorUrl, null);
});

test("a missing or invalid fresh token aborts the operation", async () => {
    for (const response of [
        { ok: false },
        { ok: true, json: async () => ({ csrf_token: "invalid" }) },
    ]) {
        const intercept = swaggerRequestInterceptor(page, csrf, async () => response);
        await assert.rejects(intercept({ url: "/api/v1/auth/login/", method: "POST" }), /CSRF/);
    }
});

test("export retains the DRF Accept type and multipart preserves the body", async () => {
    const intercept = swaggerRequestInterceptor(page, csrf, async () => ({
        ok: true,
        json: async () => ({ csrf_token: token }),
    }));
    const request = await intercept({
        url: "/api/v1/execucoes/teste/exportacoes/",
        method: "POST",
        headers: { Accept: "text/csv" },
    });
    assert.equal(request.headers.accept, "application/json");
    const body = new FormData();
    body.append("arquivo", new Blob(["sintetico"]), "synthetic.csv");
    const upload = await intercept({ url: "/api/v1/importacoes/upload/", method: "POST", body });
    assert.equal(upload.body, body);
    assert.equal(upload.headers["content-type"], undefined);
});
