// A region that scrolls (UI-14): a stop of the keyboard with a name only while its content is larger than it.
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { defineComponent, h, withDirectives } from "vue";
import { markScrolling, vScrollable } from "../../src/components/scrolling";

/** A region whose content is as wide as given, in a box 100 pixels wide (jsdom does no layout). */
function region(content: number, html = ""): HTMLElement {
  const element = document.createElement("div");
  element.innerHTML = html;
  Object.defineProperty(element, "clientWidth", { value: 100, configurable: true });
  Object.defineProperty(element, "scrollWidth", { value: content, configurable: true });
  Object.defineProperty(element, "clientHeight", { value: 50, configurable: true });
  Object.defineProperty(element, "scrollHeight", { value: 50, configurable: true });
  return element;
}

describe("a region that scrolls", () => {
  it("is reached by the keyboard and named after its table's caption while it scrolls", () => {
    const element = region(300, "<table><caption> Jobs </caption></table>");
    markScrolling(element);
    expect(element.tabIndex).toBe(0);
    expect(element.getAttribute("role")).toBe("group");
    expect(element.getAttribute("aria-label")).toBe("Jobs");
  });

  it("takes the name given before the caption, and else the heading of its card", () => {
    const given = region(300, "<table><caption>Jobs</caption></table>");
    markScrolling(given, "Output");
    expect(given.getAttribute("aria-label")).toBe("Output");
    const card = document.createElement("section");
    card.className = "card";
    card.innerHTML = '<h2 class="card-title">Metrics</h2>';
    const inner = region(300);
    card.append(inner);
    markScrolling(inner);
    expect(inner.getAttribute("aria-label")).toBe("Metrics");
  });

  it("is no stop of the keyboard once everything fits", () => {
    const element = region(300, "<table><caption>Jobs</caption></table>");
    markScrolling(element);
    Object.defineProperty(element, "scrollWidth", { value: 100, configurable: true });
    markScrolling(element);
    expect(element.hasAttribute("tabindex")).toBe(false);
    expect(element.hasAttribute("role")).toBe(false);
    expect(element.hasAttribute("aria-label")).toBe(false);
  });

  it("is marked by the directive when it is mounted, without a ResizeObserver too", () => {
    const Wide = defineComponent({
      render: () =>
        withDirectives(h("div", { class: "table-responsive" }, [h("table")]), [
          [vScrollable, "Wide"],
        ]),
    });
    const wrapper = mount(Wide, { attachTo: document.body });
    expect(wrapper.find(".table-responsive").attributes("tabindex")).toBeUndefined();
    wrapper.unmount();
  });
});
