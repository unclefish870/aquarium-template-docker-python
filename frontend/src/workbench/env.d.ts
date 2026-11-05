/**
 * Whether this build has the workbench (UI-12): only a build in the dev container has it, the image's never
 * (vite.config.ts). A `false` here removes the workbench and its development packages from the bundle.
 */
declare const __WORKBENCH__: boolean;
