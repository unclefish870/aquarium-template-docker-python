// stylelint checks the Sass partials (UI-06): the standard rules for SCSS, and no colour of their own. Every colour
// is a token of ui.json, so a hex value, a colour name and a colour function fail.
export default {
  extends: ["stylelint-config-standard-scss"],
  rules: {
    "color-no-hex": true,
    "color-named": "never",
    "function-disallowed-list": [
      "rgb",
      "rgba",
      "hsl",
      "hsla",
      "hwb",
      "lab",
      "lch",
      "oklab",
      "oklch",
    ],
  },
  overrides: [
    {
      // The class names of CodeMirror and of the packages of blocks are theirs; the template's own are kebab-case.
      files: [
        "src/styles/_editor.scss",
        "src/panes/panes.scss", // aquarium:block panes
        "src/api-docs/swagger.scss", // aquarium:block external-access
      ],
      rules: { "selector-class-pattern": null },
    },
  ],
};
