// The sections of the workbench (UI-12): one for every tool of the package with a visible part, with a live example
// and its rule of use. Each names its row of the purpose table (STK-02); a test checks that every row of the interface
// table has a section or stands in WITHOUT_SECTION. The texts of a section are `vue.workbench.section.<id>.title` and
// `.rule`. The example of a building block lies in the block's own folder and its entry between the block's markers,
// so that pruning the block removes both (BLK-03).
// An example shown in both schemes is drawn twice, light and dark side by side; it names its fields with useId(), so
// that both stay apart. Examples that follow the page's scheme only, or act on the whole app, are drawn once.
import type { Component } from "vue";
import WorkbenchApiDocs from "../api-docs/WorkbenchApiDocs.vue"; // aquarium:block external-access
import WorkbenchCharts from "../charts/WorkbenchCharts.vue";
import WorkbenchConnections from "../connections/WorkbenchConnections.vue";
import WorkbenchDashboard from "../dashboard/WorkbenchDashboard.vue"; // aquarium:block dashboard
import WorkbenchCues from "../feedback/WorkbenchCues.vue"; // aquarium:block feedback
import WorkbenchInstallable from "../installable-app/WorkbenchInstallable.vue"; // aquarium:block installable-app
import WorkbenchLogView from "../logview/WorkbenchLogView.vue";
import WorkbenchAccesses from "../outside/WorkbenchAccesses.vue"; // aquarium:block external-access
import WorkbenchPanes from "../panes/WorkbenchPanes.vue"; // aquarium:block panes
import WorkbenchSortable from "../sortable/WorkbenchSortable.vue"; // aquarium:block sortable
import WorkbenchQrCode from "../two-factor/WorkbenchQrCode.vue"; // aquarium:block two-factor
import WorkbenchUserSecrets from "../user-secrets/WorkbenchUserSecrets.vue"; // aquarium:block user-secrets
import AlertsExample from "./sections/AlertsExample.vue";
import AutoAnimateExample from "./sections/AutoAnimateExample.vue";
import AvatarsExample from "./sections/AvatarsExample.vue";
import ButtonsExample from "./sections/ButtonsExample.vue";
import CardsExample from "./sections/CardsExample.vue";
import ComboBoxExample from "./sections/ComboBoxExample.vue";
import ConnectionExample from "./sections/ConnectionExample.vue";
import ContrastTable from "./sections/ContrastTable.vue";
import DiffExample from "./sections/DiffExample.vue";
import EditorExample from "./sections/EditorExample.vue";
import EmptyExample from "./sections/EmptyExample.vue";
import FeedbackExample from "./sections/FeedbackExample.vue";
import FocusExample from "./sections/FocusExample.vue";
import FormExample from "./sections/FormExample.vue";
import FormsExample from "./sections/FormsExample.vue";
import FrameExample from "./sections/FrameExample.vue";
import IconsExample from "./sections/IconsExample.vue";
import InputsExample from "./sections/InputsExample.vue";
import IslandsExample from "./sections/IslandsExample.vue";
import KeysExample from "./sections/KeysExample.vue";
import KeyValueExample from "./sections/KeyValueExample.vue";
import ModernExample from "./sections/ModernExample.vue";
import MotionExample from "./sections/MotionExample.vue";
import PasswordExample from "./sections/PasswordExample.vue";
import RollingExample from "./sections/RollingExample.vue";
import SettingExample from "./sections/SettingExample.vue";
import SignalsExample from "./sections/SignalsExample.vue";
import SkeletonExample from "./sections/SkeletonExample.vue";
import StatusExample from "./sections/StatusExample.vue";
import StepsExample from "./sections/StepsExample.vue";
import TableExample from "./sections/TableExample.vue";
import TabsExample from "./sections/TabsExample.vue";
import ThemeExample from "./sections/ThemeExample.vue";
import TimelineExample from "./sections/TimelineExample.vue";
import TokensTable from "./sections/TokensTable.vue";
import TransferExample from "./sections/TransferExample.vue";
import TypographyExample from "./sections/TypographyExample.vue";
import ViewTransitionExample from "./sections/ViewTransitionExample.vue";
import VirtualExample from "./sections/VirtualExample.vue";

/** The groups of the contents, in their order; each name is the text vue.workbench.group.<group>. */
export const GROUPS = [
  "foundation",
  "elements",
  "forms",
  "data",
  "motion",
  "pages",
  "blocks",
] as const;
type Group = (typeof GROUPS)[number];

export interface Section {
  /** The section's anchor and the key of its texts. */
  id: string;
  /** The row of the purpose table (STK-02) the section shows, as its first column names it. */
  purpose: string;
  group: Group;
  /** The tool as its package or component is named, untranslated. */
  tool: string;
  /** The example drawn in the light and the dark scheme side by side. */
  schemes: boolean;
  /** The building block the tool belongs to; without one it is part of the base. */
  block?: string;
  example: Component;
}

export const SECTIONS: readonly Section[] = [
  {
    id: "tokens",
    purpose: "Styling",
    group: "foundation",
    tool: "ui.json",
    schemes: false,
    example: TokensTable,
  },
  {
    id: "contrast",
    purpose: "Contrast",
    group: "foundation",
    tool: "WCAG 2.2, APCA (Color.js)",
    schemes: false,
    example: ContrastTable,
  },
  {
    id: "typography",
    purpose: "Fonts",
    group: "foundation",
    tool: "Geist, Geist Mono",
    schemes: true,
    example: TypographyExample,
  },
  {
    id: "theme",
    purpose: "Theme",
    group: "foundation",
    tool: "ThemeSwitch",
    schemes: true,
    example: ThemeExample,
  },
  {
    id: "icons",
    purpose: "Icons",
    group: "foundation",
    tool: "@lucide/vue",
    schemes: true,
    example: IconsExample,
  },
  {
    id: "focus",
    purpose: "Styling",
    group: "foundation",
    tool: "--color-focus, --outline",
    schemes: true,
    example: FocusExample,
  },
  {
    id: "frame",
    purpose: "Styling",
    group: "foundation",
    tool: "--color-sidebar-*, --color-header-background, --color-heading",
    schemes: true,
    example: FrameExample,
  },
  {
    id: "buttons",
    purpose: "Components",
    group: "elements",
    tool: "BButton (BootstrapVueNext)",
    schemes: true,
    example: ButtonsExample,
  },
  {
    id: "alerts",
    purpose: "Components",
    group: "elements",
    tool: "BAlert (BootstrapVueNext)",
    schemes: true,
    example: AlertsExample,
  },
  {
    id: "status",
    purpose: "Components",
    group: "elements",
    tool: "StatusBadge, StatusDot",
    schemes: true,
    example: StatusExample,
  },
  {
    id: "cards",
    purpose: "Components",
    group: "elements",
    tool: "StatCard, TileCard",
    schemes: true,
    example: CardsExample,
  },
  {
    id: "avatars",
    purpose: "Avatars",
    group: "elements",
    tool: "InitialsAvatar, AvatarStack",
    schemes: true,
    example: AvatarsExample,
  },
  {
    id: "empty",
    purpose: "Components",
    group: "elements",
    tool: "EmptyState",
    schemes: true,
    example: EmptyExample,
  },
  {
    id: "skeleton",
    purpose: "Loading state",
    group: "elements",
    tool: "SkeletonLines",
    schemes: true,
    example: SkeletonExample,
  },
  {
    id: "steps",
    purpose: "Components",
    group: "elements",
    tool: "StepsBar",
    schemes: true,
    example: StepsExample,
  },
  {
    id: "timeline",
    purpose: "Components",
    group: "elements",
    tool: "TimelineList",
    schemes: true,
    example: TimelineExample,
  },
  {
    id: "transfer",
    purpose: "Upload and download",
    group: "elements",
    tool: "UploadZone, DownloadButton",
    schemes: false,
    example: TransferExample,
  },
  {
    id: "keyvalue",
    purpose: "Components",
    group: "elements",
    tool: "KeyValueGrid",
    schemes: true,
    example: KeyValueExample,
  },
  {
    id: "feedback",
    purpose: "Feedback and confirmation",
    group: "elements",
    tool: "notify(), confirm()",
    schemes: false,
    example: FeedbackExample,
  },
  {
    id: "keys",
    purpose: "Keyboard navigation",
    group: "elements",
    tool: "CommandPalette, ShortcutHelp",
    schemes: false,
    example: KeysExample,
  },
  {
    id: "forms",
    purpose: "Components",
    group: "forms",
    tool: "BFormGroup, BFormInput (BootstrapVueNext)",
    schemes: true,
    example: FormsExample,
  },
  {
    id: "form",
    purpose: "Forms",
    group: "forms",
    tool: "useForm, Zod, FormProblems",
    schemes: false,
    example: FormExample,
  },
  {
    id: "inputs",
    purpose: "Date, time, color, range input",
    group: "forms",
    tool: "<input> date, time, color, range",
    schemes: true,
    example: InputsExample,
  },
  {
    id: "combobox",
    purpose: "Search in the browser",
    group: "forms",
    tool: "ComboBox (Fuse.js)",
    schemes: true,
    example: ComboBoxExample,
  },
  {
    id: "setting",
    purpose: "Forms",
    group: "forms",
    tool: "SettingField",
    schemes: false,
    example: SettingExample,
  },
  {
    id: "password",
    purpose: "Password strength",
    group: "forms",
    tool: "PasswordStrength (zxcvbn-ts)",
    schemes: false,
    example: PasswordExample,
  },
  {
    id: "editor",
    purpose: "Code and longer text",
    group: "forms",
    tool: "CodeEditor (CodeMirror 6)",
    schemes: false,
    example: EditorExample,
  },
  {
    id: "diff",
    purpose: "Code and longer text",
    group: "forms",
    tool: "DiffView, WordDiff (jsdiff)",
    schemes: false,
    example: DiffExample,
  },
  {
    id: "table",
    purpose: "Data tables",
    group: "data",
    tool: "@tanstack/vue-table",
    schemes: false,
    example: TableExample,
  },
  {
    id: "virtual",
    purpose: "Long lists",
    group: "data",
    tool: "@tanstack/vue-virtual",
    schemes: false,
    example: VirtualExample,
  },
  {
    id: "charts",
    purpose: "Charts",
    group: "data",
    tool: "ECharts, ChartFrame",
    schemes: false,
    example: WorkbenchCharts,
  },
  {
    id: "logview",
    purpose: "Log and output view",
    group: "data",
    tool: "LogView (ansi_up)",
    schemes: false,
    example: WorkbenchLogView,
  },
  {
    id: "autoanimate",
    purpose: "Motion",
    group: "motion",
    tool: "@formkit/auto-animate",
    schemes: false,
    example: AutoAnimateExample,
  },
  {
    id: "spring",
    purpose: "Motion",
    group: "motion",
    tool: "motion-v",
    schemes: false,
    example: MotionExample,
  },
  {
    id: "view-transitions",
    purpose: "Motion",
    group: "motion",
    tool: "View Transitions API (app/transitions.ts)",
    schemes: false,
    example: ViewTransitionExample,
  },
  {
    id: "modern",
    purpose: "Modern finish",
    group: "motion",
    tool: "styles/_modern.scss",
    schemes: true,
    example: ModernExample,
  },
  {
    id: "rolling",
    purpose: "Motion",
    group: "motion",
    tool: "@number-flow/vue, RollingText",
    schemes: false,
    example: RollingExample,
  },
  {
    id: "islands",
    purpose: "Islands",
    group: "pages",
    tool: "SignInIsland, SetupIsland, SignedOutIsland, WaitAlert",
    schemes: false,
    example: IslandsExample,
  },
  {
    id: "connection",
    purpose: "Connection and new versions",
    group: "pages",
    tool: "FrameNotices",
    schemes: false,
    example: ConnectionExample,
  },
  {
    id: "tabs",
    purpose: "Tabs in step",
    group: "pages",
    tool: "BroadcastChannel",
    schemes: false,
    example: TabsExample,
  },
  {
    id: "signals",
    purpose: "Signals outside the page",
    group: "pages",
    tool: "Badging, Wake Lock, Web Locks (useSignals)",
    schemes: false,
    example: SignalsExample,
  },
  {
    id: "connections",
    purpose: "Calls to other services",
    group: "pages",
    tool: "ConnectionTable, WebhookTable",
    schemes: false,
    example: WorkbenchConnections,
  },
  // aquarium:begin block sortable
  {
    id: "sortable",
    purpose: "Putting a list in order",
    group: "blocks",
    tool: "SortableList (useSortable, SortableJS)",
    schemes: true,
    block: "sortable",
    example: WorkbenchSortable,
  },
  // aquarium:end block sortable
  // aquarium:begin block dashboard
  {
    id: "dashboard",
    purpose: "Arrangeable dashboard",
    group: "blocks",
    tool: "DashboardGrid (GridStack)",
    schemes: false,
    block: "dashboard",
    example: WorkbenchDashboard,
  },
  // aquarium:end block dashboard
  // aquarium:begin block panes
  {
    id: "panes",
    purpose: "Resizable panes",
    group: "blocks",
    tool: "PaneSplit (splitpanes)",
    schemes: false,
    block: "panes",
    example: WorkbenchPanes,
  },
  // aquarium:end block panes
  // aquarium:begin block feedback
  {
    id: "cues",
    purpose: "Tones, speech and notifications",
    group: "blocks",
    tool: "Web Audio, Web Speech, Notifications",
    schemes: false,
    block: "feedback",
    example: WorkbenchCues,
  },
  // aquarium:end block feedback
  // aquarium:begin block two-factor
  {
    id: "qrcode",
    purpose: "Two-factor sign-in",
    group: "blocks",
    tool: "QrCode",
    schemes: true,
    block: "two-factor",
    example: WorkbenchQrCode,
  },
  // aquarium:end block two-factor
  // aquarium:begin block installable-app
  {
    id: "installable",
    purpose: "Installable app",
    group: "blocks",
    tool: "vite-plugin-pwa (Workbox)",
    schemes: false,
    block: "installable-app",
    example: WorkbenchInstallable,
  },
  // aquarium:end block installable-app
  // aquarium:begin block external-access
  {
    id: "api_docs",
    purpose: "API reference",
    group: "blocks",
    tool: "Swagger UI",
    schemes: false,
    block: "external-access",
    example: WorkbenchApiDocs,
  },
  {
    id: "accesses",
    purpose: "Sign-in from outside",
    group: "blocks",
    tool: "django-oauth-toolkit",
    schemes: false,
    block: "external-access",
    example: WorkbenchAccesses,
  },
  // aquarium:end block external-access
  // aquarium:begin block user-secrets
  {
    id: "user_secrets",
    purpose: "Access data of users",
    group: "blocks",
    tool: "UserSecretTable, UserSecretForm",
    schemes: false,
    block: "user-secrets",
    example: WorkbenchUserSecrets,
  },
  // aquarium:end block user-secrets
];

/**
 * The rows of the purpose table's interface part (STK-02) that the workbench cannot show: tools without a visible part
 * of their own, the frame every view stands in, and pages outside the app. Their tests are elsewhere.
 */
export const WITHOUT_SECTION: readonly string[] = [
  "Server pages", // Django's error and maintenance pages, outside the app (tests/browser)
  "Program interface", // Vue, Vue Router and Pinia: the workbench itself runs on them
  "Build", // Vite
  "Layout", // the frame around every view, the workbench's own included
  "Server state", // Pinia Colada
  "Behavior", // VueUse
  "Texts", // the words of every section
  "Workbench", // this page
  "Demo data", // Faker, in the examples
];
