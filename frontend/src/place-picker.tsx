import { Combobox, ComboboxContent, ComboboxEmpty, ComboboxInput, ComboboxItem, ComboboxList } from "./components/ui/combobox";

export interface Province { code: string; name_vi: string; name_en: string; wards: string[] }

export function PlacePicker<Place>({ label, placeholder, empty, field, places, name, value, onChange }: {
  label: string; placeholder: string; empty: string; field: string; places: Place[]; name: (place: Place) => string; value: Place | null; onChange: (place: Place | null) => void;
}) {
  return <label>{label}<Combobox name={field} items={places} itemToStringLabel={name} value={value} onValueChange={onChange} required autoHighlight>
    <ComboboxInput placeholder={placeholder} />
    <ComboboxContent>
      <ComboboxEmpty>{empty}</ComboboxEmpty>
      <ComboboxList>{(place: Place) => <ComboboxItem key={name(place)} value={place} className="min-h-11 text-base">{name(place)}</ComboboxItem>}</ComboboxList>
    </ComboboxContent>
  </Combobox></label>;
}
