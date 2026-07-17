import { useCallback, useMemo, useState } from "react";
import { Select as AntdSelect, type SelectProps } from "antd";
import type {
  BaseOptionType,
  DefaultOptionType,
  SelectHandler,
} from "@rc-component/select/lib/Select";
import { buildSearchableOptions, normalizeSearchValue } from "./search";

export type SearchMode = "local" | "remote" | "off";

export type AppSelectProps<
  ValueType = unknown,
  OptionType extends BaseOptionType | DefaultOptionType = DefaultOptionType
> = SelectProps<ValueType, OptionType> & { searchMode?: SearchMode };

/**
 * 项目统一 Select 组件。
 * 默认对本地 options 启用中文模糊、拼音全拼和首字母搜索；
 * 对少量固定枚举值或远程搜索场景可通过 searchMode 显式关闭或切换模式。
 */
function Select<
  ValueType = unknown,
  OptionType extends BaseOptionType | DefaultOptionType = DefaultOptionType
>({
  searchMode = "local",
  options,
  filterOption,
  showSearch,
  searchValue,
  onSearch,
  onChange,
  onSelect,
  onOpenChange,
  ...props
}: AppSelectProps<ValueType, OptionType>) {
  const [internalSearchValue, setInternalSearchValue] = useState("");
  const searchValueControlled = typeof searchValue !== "undefined";

  const searchableOptions = useMemo(
    () =>
      searchMode === "local"
        ? buildSearchableOptions(
            options as Array<BaseOptionType | DefaultOptionType> | undefined
          )
        : options,
    [options, searchMode]
  );

  const resolvedFilterOption = useMemo(() => {
    if (searchMode === "remote") {
      return filterOption ?? false;
    }

    if (searchMode === "off") {
      return false;
    }

    if (typeof filterOption !== "undefined") {
      return filterOption;
    }

    return (input: string, option?: BaseOptionType | DefaultOptionType) => {
      const normalizedInput = normalizeSearchValue(input);
      if (!normalizedInput) return true;

      const searchText =
        option &&
        "searchText" in option &&
        typeof option.searchText === "string"
          ? option.searchText
          : "";

      return searchText.includes(normalizedInput);
    };
  }, [filterOption, searchMode]);

  const resolvedShowSearch = searchMode === "off" ? false : showSearch ?? true;
  const resetSearchValue = useCallback(() => {
    if (!searchValueControlled) {
      setInternalSearchValue("");
    }
  }, [searchValueControlled]);

  const handleSearch = useCallback(
    (value: string) => {
      if (!searchValueControlled) {
        setInternalSearchValue(value);
      }
      onSearch?.(value);
    },
    [onSearch, searchValueControlled]
  );

  const handleChange = useCallback<NonNullable<SelectProps<ValueType, OptionType>["onChange"]>>(
    (value, option) => {
      resetSearchValue();
      onChange?.(value, option);
    },
    [onChange, resetSearchValue]
  );

  const handleSelect = useCallback<SelectHandler<unknown, OptionType>>(
    (value, option) => {
      resetSearchValue();
      (onSelect as SelectHandler<unknown, OptionType> | undefined)?.(value, option);
    },
    [onSelect, resetSearchValue]
  );

  const handleOpenChange = useCallback(
    (open: boolean) => {
      if (open) {
        resetSearchValue();
      }
      onOpenChange?.(open);
    },
    [onOpenChange, resetSearchValue]
  );

  return (
    <AntdSelect<ValueType, OptionType>
      {...props}
      options={searchableOptions as OptionType[] | undefined}
      showSearch={resolvedShowSearch}
      filterOption={resolvedFilterOption}
      searchValue={searchValueControlled ? searchValue : internalSearchValue}
      onSearch={resolvedShowSearch ? handleSearch : undefined}
      onChange={handleChange}
      onSelect={handleSelect}
      onOpenChange={handleOpenChange}
    />
  );
}

export default Select;
