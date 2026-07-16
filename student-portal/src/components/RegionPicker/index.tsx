import { Picker, Text, View } from "@tarojs/components";
import { buildRegionPayload, normalizeRegionCodes, regionOptions, type RegionOption, type RegionPayload } from "@/utils/region";

type RegionPickerProps = {
  value?: unknown;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
  onChange: (value: RegionPayload) => void;
};

function selectedIndex(options: RegionOption[], code?: string) {
  const index = options.findIndex((item) => item.value === code);
  return index >= 0 ? index : 0;
}

function optionLabels(options: RegionOption[]) {
  return options.map((item) => item.label);
}

function firstCode(options: RegionOption[] | undefined) {
  return options?.[0]?.value || "";
}

/** Render a cross-end province/city/district picker without Taro region mode. */
function RegionPicker({ value, placeholder = "请选择地区", disabled = false, className = "", onChange }: RegionPickerProps) {
  const codes = normalizeRegionCodes(value);
  const provinceOptions = regionOptions;
  const province = provinceOptions.find((item) => item.value === codes[0]) || null;
  const cityOptions = province?.children || [];
  const city = cityOptions.find((item) => item.value === codes[1]) || null;
  const districtOptions = city?.children || [];
  const district = districtOptions.find((item) => item.value === codes[2]) || null;
  const hasValue = Boolean(province || city || district);

  function emit(nextCodes: string[]) {
    onChange(buildRegionPayload(nextCodes.filter(Boolean)));
  }

  function changeProvince(index: number) {
    const nextProvince = provinceOptions[index] || provinceOptions[0];
    const nextCityCode = firstCode(nextProvince?.children);
    const nextDistrictCode = firstCode(nextProvince?.children?.[0]?.children);
    emit([nextProvince?.value || "", nextCityCode, nextDistrictCode]);
  }

  function changeCity(index: number) {
    const nextCity = cityOptions[index] || cityOptions[0];
    const nextDistrictCode = firstCode(nextCity?.children);
    emit([province?.value || firstCode(provinceOptions), nextCity?.value || "", nextDistrictCode]);
  }

  function changeDistrict(index: number) {
    const nextDistrict = districtOptions[index] || districtOptions[0];
    emit([province?.value || firstCode(provinceOptions), city?.value || firstCode(cityOptions), nextDistrict?.value || ""]);
  }

  return (
    <View className={`region-picker ${className} ${disabled ? "disabled" : ""}`}>
      {!hasValue ? <Text className="region-picker-placeholder">{placeholder}</Text> : null}
      <View className="region-picker-row">
        <View className="region-picker-column">
          <Picker mode="selector" range={optionLabels(provinceOptions)} value={selectedIndex(provinceOptions, province?.value)} disabled={disabled} onChange={(event) => changeProvince(Number(event.detail.value))}>
            <View className={`region-picker-segment ${province ? "" : "placeholder"}`}>
              <Text>{province?.label || "省份"}</Text>
            </View>
          </Picker>
        </View>
        <View className="region-picker-column">
          <Picker mode="selector" range={optionLabels(cityOptions)} value={selectedIndex(cityOptions, city?.value)} disabled={disabled || !province} onChange={(event) => changeCity(Number(event.detail.value))}>
            <View className={`region-picker-segment ${city ? "" : "placeholder"}`}>
              <Text>{city?.label || "城市"}</Text>
            </View>
          </Picker>
        </View>
        <View className="region-picker-column">
          <Picker mode="selector" range={optionLabels(districtOptions)} value={selectedIndex(districtOptions, district?.value)} disabled={disabled || !city} onChange={(event) => changeDistrict(Number(event.detail.value))}>
            <View className={`region-picker-segment ${district ? "" : "placeholder"}`}>
              <Text>{district?.label || "区县"}</Text>
            </View>
          </Picker>
        </View>
      </View>
    </View>
  );
}

export default RegionPicker;
