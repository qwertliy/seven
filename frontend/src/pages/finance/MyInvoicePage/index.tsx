import InvoiceApplicationPage from "@/pages/finance/InvoiceApplicationPage";

/**
 * Render invoice applications submitted by the current user.
 */
function MyInvoicePage() {
  return <InvoiceApplicationPage mode="mine" title="我的发票" />;
}

export default MyInvoicePage;
