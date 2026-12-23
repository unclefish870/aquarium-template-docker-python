// dependency-cruiser checks which file of the interface may import which (UI-09): the rules that neither TypeScript
// nor ESLint see, because each import is fine on its own.

// The building blocks with a folder of their own under src/ (BLK-02).
const BLOCKS = "api-docs|connections|dashboard|feedback|installable-app|outside|panes|sortable|two-factor|user-secrets";

export default {
  forbidden: [
    {
      name: "no-circular",
      comment: "Two files that import each other cannot be understood or tested apart.",
      severity: "error",
      from: {},
      to: { circular: true, viaOnly: { dependencyTypesNot: ["type-only"] } },
    },
    {
      name: "not-to-unresolvable",
      comment: "An import that leads nowhere.",
      severity: "error",
      from: {},
      // The service worker's registration is a module the PWA plugin makes up in the build.
      to: { couldNotResolve: true, pathNot: "^virtual:" },
    },
    {
      name: "sources-not-to-tests-or-build",
      comment: "What the browser gets never imports a test or a step of the build.",
      severity: "error",
      from: { path: "^src/" },
      to: { path: "^(tests|build)/" },
    },
    {
      name: "development-packages-only-in-the-workbench",
      comment: "A development package never reaches a shipped program (SEC-13); the workbench is left out of it.",
      severity: "error",
      from: { path: "^src/", pathNot: "^src/workbench/|\\.d\\.ts$" },
      to: { dependencyTypes: ["npm-dev"], dependencyTypesNot: ["type-only"] },
    },
    {
      name: "islands-and-pages-not-to-the-app",
      comment: "The islands and the Django pages load without the app (UI-03); they share only components.",
      severity: "error",
      from: { path: "^src/(islands|pages)/" },
      to: { path: "^src/app/" },
    },
    {
      name: "blocks-are-independent",
      comment: "A building block is removed alone (BLK-05), so none imports another.",
      severity: "error",
      from: { path: `^src/(${BLOCKS})/` },
      to: { path: `^src/(${BLOCKS})/`, pathNot: "^src/$1/" },
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" },
    tsPreCompilationDeps: true,
    tsConfig: { fileName: "tsconfig.json" },
    enhancedResolveOptions: { exportsFields: ["exports"], conditionNames: ["import", "types", "default"] },
  },
};
