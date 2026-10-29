// @vitest-environment node
// No data: addresses in the built stylesheets (SEC-08): each image becomes a file.
import { describe, expect, it } from "vitest";
import { type DataUrl, decodeDataUrl, imageName, replaceDataUrls } from "../../build/data-urls.ts";

describe("data-urls", () => {
  it("names each image after its stylesheet, so that Swagger UI's stay out of the app's shell", () => {
    expect(imageName("swagger-B1xoSpuA.css", "image/svg+xml")).toBe("swagger-image.svg");
    expect(imageName("site-BFSIaW3O.css", "image/png")).toBe("site-image.png");
    expect(imageName("assets/other.css", "image/gif")).toBe("other-image.gif");
  });

  it("replaces every kind of data: address and hands over the decoded image", () => {
    const found: DataUrl[] = [];
    const css = [
      `.a{background:url("data:image/svg+xml,%3csvg xmlns='http://www.w3.org/2000/svg'/%3e")}`,
      `.b{background:url('data:image/svg+xml,<svg fill="%23fff"/>')}`,
      `.c{mask:url("data:image/svg+xml;charset=utf-8,<svg xmlns=\\"x\\"/>")}`,
      `.d{background:url(data:image/png;base64,iVBORw0K)}`,
      `.e{background:url("/static/build/vue/file-AAAAAAAA.svg")}`,
    ].join("\n");
    let number = 0;
    const result = replaceDataUrls(css, (image) => {
      found.push(image);
      number += 1;
      return `/static/build/vue/image-${number}.svg`;
    });
    expect(result).not.toContain("data:");
    expect(result).toContain('.a{background:url("/static/build/vue/image-1.svg")}');
    expect(result).toContain('.e{background:url("/static/build/vue/file-AAAAAAAA.svg")}');
    expect(found.map((image) => image.content.toString("utf-8").slice(0, 25))).toEqual([
      "<svg xmlns='http://www.w3",
      '<svg fill="#fff"/>',
      '<svg xmlns="x"/>',
      Buffer.from("iVBORw0K", "base64").toString("utf-8"),
    ]);
    expect(found.map((image) => image.type)).toEqual([
      "image/svg+xml",
      "image/svg+xml",
      "image/svg+xml",
      "image/png",
    ]);
  });

  it("stops the build at a data: address of a type the CSP would refuse anyway", () => {
    expect(() => decodeDataUrl("font/woff2;base64,AAAA")).toThrow('of type "font/woff2"');
    expect(() => decodeDataUrl("image/svg+xml")).toThrow("data-urls");
  });
});
