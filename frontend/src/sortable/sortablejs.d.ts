// The types of SortableJS that useSortable of @vueuse/integrations names (block sortable). SortableJS ships none of
// its own; these are the options and the event this block uses, after the package's README.
declare module "sortablejs" {
  namespace Sortable {
    interface SortableEvent extends Event {
      item: HTMLElement;
      from: HTMLElement;
      to: HTMLElement;
      oldIndex?: number;
      newIndex?: number;
    }

    interface Options {
      /** The selector of the part an entry is dragged by. */
      handle?: string;
      /** The time entries slide when the order changes, in milliseconds; 0 for none. */
      animation?: number;
      /** The CSS easing of that slide. */
      easing?: string;
      chosenClass?: string;
      ghostClass?: string;
      dragClass?: string;
      onStart?: (event: SortableEvent) => void;
      onUpdate?: (event: SortableEvent) => void;
    }
  }

  class Sortable {
    constructor(element: HTMLElement, options?: Sortable.Options);
    option<K extends keyof Sortable.Options>(
      name: K,
      value?: Sortable.Options[K],
    ): Sortable.Options[K];
    destroy(): void;
  }

  export type Options = Sortable.Options;
  export default Sortable;
}
