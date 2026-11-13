// Where an island sends the browser: another page of the program. One object, so that the tests can watch it.
// Stryker disable all: hands the address to the browser, no logic; the tests replace it (QUA-11).
export const browser = {
  open(address: string): void {
    window.location.assign(address);
  },
};
