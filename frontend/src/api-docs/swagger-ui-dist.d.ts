// The part of Swagger UI's options the API reference uses (block external-access, UI-18); the package ships no types.
declare module "swagger-ui-dist/swagger-ui-es-bundle.js" {
  export interface SwaggerRequest {
    headers: Record<string, string>;
    [name: string]: unknown;
  }

  export interface SwaggerOptions {
    domNode: HTMLElement;
    spec: Record<string, unknown>;
    deepLinking: boolean;
    validatorUrl: null;
    supportedSubmitMethods: string[];
    tryItOutEnabled: boolean;
    defaultModelsExpandDepth: number;
    requestInterceptor: (request: SwaggerRequest) => SwaggerRequest;
  }

  export default function SwaggerUI(options: SwaggerOptions): unknown;
}
