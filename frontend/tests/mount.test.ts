import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, useId } from "vue";
import { mountIslands } from "../src/mount";

const Greeting = defineComponent({
  props: { name: { type: String, required: true } },
  setup: (props) => {
    const id = useId();
    return () => h("p", [`Hello ${props.name}`, h("input", { id })]);
  },
});

afterEach(() => {
  document.body.innerHTML = "";
});

describe("mountIslands", () => {
  it("mounts each island with the props from data-props, replacing the server's content", () => {
    document.body.innerHTML = `
      <div data-island="greeting" data-props='{"name": "Ada"}'><p>server</p></div>
      <div data-island="greeting" data-props='{"name": "Grace"}'></div>`;
    expect(mountIslands({ greeting: Greeting })).toBe(2);
    expect(document.body.textContent).not.toContain("server");
    expect(document.body.textContent).toContain("Hello Ada");
    expect(document.body.textContent).toContain("Hello Grace");
  });

  it("gives every island ids of its own", () => {
    document.body.innerHTML = `
      <div data-island="greeting" data-props='{"name": "Ada"}'></div>
      <div data-island="greeting" data-props='{"name": "Grace"}'></div>`;
    mountIslands({ greeting: Greeting });
    const ids = [...document.querySelectorAll("input")].map((input) => input.id);
    expect(new Set(ids).size).toBe(2);
  });

  it("leaves an unknown island as the server rendered it and says so", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    document.body.innerHTML = `<div data-island="other"><p>server</p></div>`;
    expect(mountIslands({ greeting: Greeting })).toBe(0);
    expect(document.body.textContent).toContain("server");
    expect(error).toHaveBeenCalledWith("no island is called other");
  });
});
