// Where an island sends the browser: another page of the program. One object, so that the tests can watch it.
export const browser = {
  open(address: string): void {
    window.location.assign(address);
  },
};
