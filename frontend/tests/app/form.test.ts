// useForm (UI-08): the generated Zod schema checks first, in the interface's language; the server's answer goes to
// its field; on 412 the input stays.
import { describe, expect, it } from "vitest";
import { defineComponent, h } from "vue";
import { dirJobInput, newUserInput } from "../../src/api/generated";
import { ApiError } from "../../src/api/http";
import { type Form, useForm } from "../../src/app/form";
import { mountPart } from "./mount";

async function form<S extends Parameters<typeof useForm>[0]>(
  schema: S,
  initial: Parameters<typeof useForm<S>>[1],
  submit: () => Promise<unknown>,
): Promise<Form<S>> {
  let made: Form<S> | undefined;
  await mountPart(
    defineComponent({
      setup() {
        made = useForm(schema, initial, submit);
        return () => h("div");
      },
    }),
  );
  if (made === undefined) {
    throw new Error("no form");
  }
  return made;
}

describe("useForm", () => {
  it("checks the values with the schema and names each wrong field in the interface's language", async () => {
    let sent = 0;
    const user = await form(newUserInput, { name: "", password: "" }, async () => sent++);
    expect(await user.send()).toBe(false);
    expect(user.errors).toEqual({ password: "Please fill this in." });
    expect(user.state("password")).toBe(false);
    expect(user.state("name")).toBeNull();
    expect(user.invalid).toBe(true);
    expect(sent).toBe(0);
  });

  it("names the limits of numbers", async () => {
    const jobs = await form(dirJobInput, { limit: 5000 }, async () => undefined);
    expect(await jobs.send()).toBe(false);
    expect(jobs.errors.limit).toBe("At most 1,000.");
  });

  it("sends valid values and clears the messages", async () => {
    let sent = 0;
    const user = await form(newUserInput, { name: "", password: "" }, async () => sent++);
    await user.send();
    Object.assign(user.values, { name: "ben", password: "long enough" });
    expect(await user.send()).toBe(true);
    expect(user.errors).toEqual({});
    expect(user.state("name")).toBeNull();
    expect(sent).toBe(1);
  });

  it("puts the server's message on the field it names, else above the form", async () => {
    const report = {
      message: "The name is taken.",
      exit_code: 5,
      error_id: null,
      argument: "name",
    };
    const user = await form(newUserInput, { name: "ben", password: "long enough" }, async () => {
      throw new ApiError(422, report);
    });
    expect(await user.send()).toBe(false);
    expect(user.errors.name).toBe("The name is taken.");
    const other = await form(newUserInput, { name: "ben", password: "long enough" }, async () => {
      throw new ApiError(
        429,
        { ...report, message: "Try again in 30 seconds.", argument: null },
        30,
      );
    });
    await other.send();
    expect(other.failure).toBe("Try again in 30 seconds.");
  });

  it("keeps the input when the record changed in the meantime", async () => {
    const user = await form(newUserInput, { name: "ben", password: "long enough" }, async () => {
      throw new ApiError(412, null);
    });
    expect(await user.send()).toBe(false);
    expect(user.changed).toBe(true);
    expect(user.values.name).toBe("ben");
    user.reset({ name: "", password: "" });
    expect(user.changed).toBe(false);
  });

  it("says when the server cannot be reached", async () => {
    const user = await form(newUserInput, { name: "ben", password: "long enough" }, async () => {
      throw new TypeError("Failed to fetch");
    });
    await user.send();
    expect(user.failure).toBe("The server cannot be reached.");
  });
});
