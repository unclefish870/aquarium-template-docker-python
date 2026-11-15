// Swagger UI for the API reference (block external-access, UI-18): the options, and the one place that loads it.
// It comes as a chunk of its own when the page opens, so no other page carries it.
import type { SwaggerOptions, SwaggerRequest } from "swagger-ui-dist/swagger-ui-es-bundle.js";
import { CSRF_COOKIE } from "../api/generated";
import { csrfToken } from "../api/http";

/**
 * The document without the schemes of the authorization code: those are MCP's (scheme `mcp`), whose tokens the API
 * refuses, and Swagger UI is no client a user could allow. "Authorize" keeps the bearer token and client credentials.
 */
function withoutCodeFlow(spec: Record<string, unknown>): Record<string, unknown> {
  const components = spec.components as
    | { securitySchemes?: Record<string, { flows?: object }> }
    | undefined;
  const schemes = components?.securitySchemes;
  if (schemes === undefined) {
    return spec;
  }
  const kept = Object.fromEntries(
    Object.entries(schemes).filter(
      ([, scheme]) => !(scheme.flows !== undefined && "authorizationCode" in scheme.flows),
    ),
  );
  return { ...spec, components: { ...components, securitySchemes: kept } };
}

/**
 * The options of Swagger UI: read-only in operation, "Try it out" in development mode only; no call
 * to the validator on the internet, no address of its own (deep links), the token on every call.
 */
export function swaggerOptions(
  element: HTMLElement,
  spec: Record<string, unknown>,
  development: boolean,
): SwaggerOptions {
  return {
    domNode: element,
    spec: withoutCodeFlow(spec),
    deepLinking: false,
    validatorUrl: null,
    supportedSubmitMethods: development ? ["get", "post", "delete"] : [],
    tryItOutEnabled: false,
    defaultModelsExpandDepth: 0,
    requestInterceptor: (request: SwaggerRequest) => {
      request.headers["X-CSRFToken"] = csrfToken(CSRF_COOKIE);
      return request;
    },
  };
}

/**
 * Swagger UI's layout brings a heading of the first level; inside the app's page, which has one already, it counts
 * as one of the second level, so that the headings of its groups follow in order (UI-14). Swagger UI draws parts
 * again whenever they open, so a watcher keeps it so until it is disconnected. Its `main` element stays: no role may
 * replace that of `main`, and its layout would have to be copied to change it.
 */
export function fitIntoThePage(element: HTMLElement): MutationObserver {
  const fit = () => {
    for (const heading of element.querySelectorAll("h1:not([aria-level])")) {
      heading.setAttribute("aria-level", "2");
    }
  };
  fit();
  const watcher = new MutationObserver(fit);
  watcher.observe(element, { childList: true, subtree: true });
  return watcher;
}

/** Renders the reference into the element; Swagger UI owns the element's content from then on. */
export async function renderReference(
  element: HTMLElement,
  spec: Record<string, unknown>,
  development: boolean,
): Promise<MutationObserver> {
  const [{ default: SwaggerUI }] = await Promise.all([
    import("swagger-ui-dist/swagger-ui-es-bundle.js"),
    import("swagger-ui-dist/swagger-ui.css"),
    import("./swagger.scss"),
  ]);
  const watcher = fitIntoThePage(element);
  SwaggerUI(swaggerOptions(element, spec, development));
  return watcher;
}
