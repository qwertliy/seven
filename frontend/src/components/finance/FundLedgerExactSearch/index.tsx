import { useCallback, useEffect, useRef, useState } from "react";
import { Button, Input, message } from "antd";
import { CheckCircle2, Search } from "lucide-react";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash } from "@/pages/crm/cCrmShared";
import type { FinanceFundLedgerItem } from "@/api/crm";

const EXACT_LEDGER_NO_PATTERN = /^FL\d{12}$/i;

type FundLedgerExactSearchProps = {
  value?: FinanceFundLedgerItem | null;
  onChange: (ledger: FinanceFundLedgerItem | null) => void;
  loadLedgers: (ledgerNo: string) => Promise<FinanceFundLedgerItem[]>;
  disabled?: boolean;
  minUnsettledAmount?: number;
  placeholder?: string;
  emptyDescription?: string;
};

/**
 * Search matchable fund ledgers by exact ledger number and select one result.
 */
function FundLedgerExactSearch({
  value,
  onChange,
  loadLedgers,
  disabled,
  minUnsettledAmount,
  placeholder = "请输入完整流水号",
  emptyDescription = "输入流水号并点击搜索后展示精确匹配结果",
}: FundLedgerExactSearchProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [ledgerNo, setLedgerNo] = useState("");
  const [searched, setSearched] = useState(false);
  const [matchedLedger, setMatchedLedger] = useState<FinanceFundLedgerItem | null>(null);
  const [loading, setLoading] = useState(false);
  const lastAutoSearchLedgerNoRef = useRef("");
  const insufficientAmount = Boolean(
    matchedLedger && minUnsettledAmount !== undefined && Number(matchedLedger.unsettledAmount || 0) < minUnsettledAmount,
  );

  const search = useCallback(async (searchLedgerNo = ledgerNo) => {
    const normalizedLedgerNo = searchLedgerNo.trim().toUpperCase();
    if (!normalizedLedgerNo) {
      messageApi.warning("请输入流水号后再搜索");
      return;
    }
    setLoading(true);
    setSearched(true);
    onChange(null);
    try {
      const nextItems = await loadLedgers(normalizedLedgerNo);
      const nextLedger = nextItems[0] || null;
      setMatchedLedger(nextLedger);
      if (!nextLedger) {
        messageApi.info("未找到可关联的收款流水");
      } else if (minUnsettledAmount !== undefined && Number(nextLedger.unsettledAmount || 0) < minUnsettledAmount) {
        messageApi.warning("该流水未匹配金额不足");
      } else {
        onChange(nextLedger);
      }
    } catch (error) {
      setMatchedLedger(null);
      messageApi.error(error instanceof Error ? error.message : "搜索收款流水失败");
    } finally {
      setLoading(false);
    }
  }, [ledgerNo, loadLedgers, messageApi, minUnsettledAmount, onChange]);

  useEffect(() => {
    const normalizedLedgerNo = ledgerNo.trim().toUpperCase();
    if (
      disabled ||
      loading ||
      !EXACT_LEDGER_NO_PATTERN.test(normalizedLedgerNo) ||
      lastAutoSearchLedgerNoRef.current === normalizedLedgerNo
    ) {
      return;
    }
    const timer = window.setTimeout(() => {
      lastAutoSearchLedgerNoRef.current = normalizedLedgerNo;
      void search(normalizedLedgerNo);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [disabled, ledgerNo, loading, search]);

  return (
    <div className="space-y-3">
      {contextHolder}
      <div className="flex gap-2">
        <Input
          allowClear
          disabled={disabled || loading}
          value={ledgerNo}
          placeholder={placeholder}
          onChange={(event) => {
            const nextLedgerNo = event.target.value.trim().toUpperCase();
            if (nextLedgerNo !== lastAutoSearchLedgerNoRef.current) {
              lastAutoSearchLedgerNoRef.current = "";
              setMatchedLedger(null);
              setSearched(false);
              onChange(null);
            }
            setLedgerNo(nextLedgerNo);
          }}
          onPressEnter={(event) => {
            event.preventDefault();
            event.stopPropagation();
            void search();
          }}
        />
        <Button icon={<Search size={16} />} loading={loading} disabled={disabled} onClick={() => void search()}>
          搜索
        </Button>
      </div>
      {matchedLedger ? (
        <button
          type="button"
          className={`relative min-h-[116px] w-full rounded-[8px] border px-4 py-3 text-left transition ${
            value?.id === matchedLedger.id
              ? "border-emerald-500 bg-emerald-50 shadow-[0_0_0_2px_rgba(16,185,129,0.16)]"
              : "border-slate-200 bg-white hover:border-blue-300 hover:bg-blue-50/40"
          } ${insufficientAmount ? "cursor-not-allowed border-amber-200 bg-amber-50/70" : ""}`}
          disabled={insufficientAmount}
          onClick={() => onChange(matchedLedger)}
        >
          {value?.id === matchedLedger.id ? (
            <span className="absolute bottom-3 right-3 inline-flex h-6 w-6 items-center justify-center rounded-full bg-emerald-600 text-white shadow-sm">
              <CheckCircle2 size={15} />
            </span>
          ) : null}
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <span>{matchedLedger.ledgerNo}</span>
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {matchedLedger.counterpartyName || "未知对方"} / {matchedLedger.sourceNo || "无来源单号"}
              </div>
            </div>
            <div className="text-right text-xs text-slate-500">
              <div>{dateTimeOrDash(matchedLedger.occurredAt)}</div>
              <div className={insufficientAmount ? "mt-1 font-medium text-amber-700" : "mt-1 font-medium text-emerald-700"}>
                {insufficientAmount ? "未匹配金额不足" : "已默认选中"}
              </div>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2 pr-8 text-sm sm:grid-cols-3">
            <Info label="流水金额" value={formatCurrency(matchedLedger.amount)} />
            <Info label="已匹配" value={formatCurrency(matchedLedger.settledAmount)} />
            <Info label="未匹配" value={formatCurrency(matchedLedger.unsettledAmount)} strong />
          </div>
        </button>
      ) : (
        <div className="flex min-h-[116px] items-center rounded-[8px] border border-dashed border-slate-200 bg-slate-50 px-4 py-3">
          <div>
            <div className="text-sm font-medium text-slate-700">
              {searched ? "未找到精确匹配的可关联流水" : "等待搜索流水"}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {searched ? "请核对流水号后重新搜索" : emptyDescription}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function Info({ label, value, strong }: { label: string; value?: string; strong?: boolean }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className={strong ? "mt-1 font-semibold text-emerald-700" : "mt-1 font-medium text-slate-800"}>{value || "-"}</div>
    </div>
  );
}

export default FundLedgerExactSearch;
