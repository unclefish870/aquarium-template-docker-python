// The Vue app (UI-05): the page from the server holds the element and the props as JSON.
import { createPinia } from "pinia";
import { createApp } from "vue";
import App from "./App.vue";
import type { AppProps } from "./context";
import { createAppRouter } from "./router";

const element = document.querySelector<HTMLElement>("[data-vue-app]");
if (element !== null) {
  const props = JSON.parse(element.dataset.props ?? "{}") as AppProps;
  createApp(App, { ...props })
    .use(createPinia())
    .use(createAppRouter(props.base, props.admin))
    .mount(element);
}
