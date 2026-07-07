from __future__ import annotations

from pydantic import BaseModel, Field


class ChinaumsBillQrCodeCreateRequest(BaseModel):
    order_id: int | None = Field(default=None, alias="orderId")
    business_subject_id: int | None = Field(default=None, alias="businessSubjectId")
    amount_cent: int | None = Field(default=None, alias="amountCent", ge=1)
    expire_minutes: int = Field(default=30, alias="expireMinutes", ge=5, le=1440)
    remark: str | None = None


class ChinaumsBatchBillQrCodeCreateRequest(BaseModel):
    order_ids: list[int] = Field(alias="orderIds", min_length=1, max_length=100)
    business_subject_id: int | None = Field(default=None, alias="businessSubjectId")
    expire_minutes: int = Field(default=30, alias="expireMinutes", ge=5, le=1440)
    remark: str | None = None


class ChinaumsPaymentSyncRequest(BaseModel):
    order_id: int | None = Field(default=None, alias="orderId")
    remark: str | None = None


class ChinaumsRefundRequest(BaseModel):
    payment_record_id: int | None = Field(default=None, alias="paymentRecordId")
    refund_amount_cent: int = Field(alias="refundAmountCent", ge=1)
    refund_reason: str | None = Field(default=None, alias="refundReason", max_length=255)
    remark: str | None = None


class ChinaumsBillPaymentInfo(BaseModel):
    status: str | None = None
    pay_seq_id: str | None = Field(default=None, alias="paySeqId")
    target_order_id: str | None = Field(default=None, alias="targetOrderId")
    target_sys: str | None = Field(default=None, alias="targetSys")
    pay_time: str | None = Field(default=None, alias="payTime")
    total_amount: int | None = Field(default=None, alias="totalAmount")
    buyer_pay_amount: int | None = Field(default=None, alias="buyerPayAmount")


class ChinaumsBillQueryResponse(BaseModel):
    bill_no: str | None = Field(default=None, alias="billNo")
    bill_date: str | None = Field(default=None, alias="billDate")
    bill_status: str | None = Field(default=None, alias="billStatus")
    bill_qrcode: str | None = Field(default=None, alias="billQRCode")
    notify_id: str | None = Field(default=None, alias="notifyId")
    seq_id: str | None = Field(default=None, alias="seqId")
    mid: str | None = None
    tid: str | None = None
    inst_mid: str | None = Field(default=None, alias="instMid")
    total_amount: int | None = Field(default=None, alias="totalAmount")
    bill_payment: dict | str | None = Field(default=None, alias="billPayment")


class ChinaumsPaymentNotifyPayload(BaseModel):
    bill_no: str | None = Field(default=None, alias="billNo")
    bill_date: str | None = Field(default=None, alias="billDate")
    bill_status: str | None = Field(default=None, alias="billStatus")
    bill_qrcode: str | None = Field(default=None, alias="billQRCode")
    total_amount: int | None = Field(default=None, alias="totalAmount")
    notify_id: str | None = Field(default=None, alias="notifyId")
    seq_id: str | None = Field(default=None, alias="seqId")
    mid: str | None = None
    tid: str | None = None
    inst_mid: str | None = Field(default=None, alias="instMid")
    bill_payment: dict | str | None = Field(default=None, alias="billPayment")
    sign: str | None = None
    raw: dict | None = None
