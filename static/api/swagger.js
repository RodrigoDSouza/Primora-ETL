"use strict";

function swaggerRequestInterceptor(pageUrl, csrfUrl, fetchToken = fetch) {
    const page = new URL(pageUrl);
    const tokenUrl = new URL(csrfUrl, pageUrl);
    const isSameOrigin = (url) => (
        url.origin === page.origin && url.protocol === page.protocol && !url.username && !url.password
    );
    if (!isSameOrigin(tokenUrl)) {
        throw new Error("Endpoint CSRF inválido.");
    }

    return async function intercept(request) {
        const destination = new URL(request.url, pageUrl);
        if (!isSameOrigin(destination)) {
            throw new Error("Destino externo bloqueado.");
        }

        const headers = new Headers(request.headers);
        headers.delete("x-csrftoken");
        // DRF negocia JSON antes de a view devolver o arquivo escolhido no corpo.
        headers.set("accept", "application/json");
        const method = (request.method || "GET").toUpperCase();
        if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
            const response = await fetchToken(tokenUrl.href, {
                credentials: "same-origin",
                redirect: "error",
                cache: "no-store",
                headers: { Accept: "application/json" },
            });
            if (!response.ok) {
                throw new Error("Falha ao obter o token CSRF.");
            }
            const { csrf_token: token } = await response.json();
            if (typeof token !== "string" || !/^[a-zA-Z0-9]{64}$/.test(token)) {
                throw new Error("Token CSRF inválido.");
            }
            headers.set("x-csrftoken", token);
        }

        request.url = destination.href;
        request.headers = Object.fromEntries(headers);
        request.credentials = "same-origin";
        request.redirect = "error";
        return request;
    };
}

if (typeof module !== "undefined") {
    module.exports = { swaggerRequestInterceptor };
} else {
    const root = document.getElementById("swagger-ui");
    SwaggerUIBundle({
        domNode: root,
        url: root.dataset.schema,
        requestInterceptor: swaggerRequestInterceptor(window.location.href, root.dataset.csrf),
        persistAuthorization: false,
        queryConfigEnabled: false,
        validatorUrl: null,
    });
}
