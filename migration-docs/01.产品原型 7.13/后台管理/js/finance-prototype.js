const financeActionTemplates = {
    'payment-import': {
        title: '导入银行流水',
        desc: '用于银行回单或对账文件导入，导入后先进入待匹配流水，不直接确认收入。',
        rows: [
            ['导入文件', '支持银行流水 Excel / CSV，保留原始流水号、付款方、到账时间、金额、摘要。'],
            ['匹配规则', '按合同号、订单号、应收账单号、付款方名称和金额进行自动预匹配。'],
            ['异常处理', '找不到业务对象、金额不一致、重复流水进入异常待匹配。']
        ],
        primary: '校验并导入'
    },
    'payment-create': {
        title: '新增人工收款',
        desc: '用于线下转账、历史补录、特殊收款等人工确认场景。',
        rows: [
            ['收款对象', '可关联订单、合同或应收账单。'],
            ['收款信息', '录入收款金额、方式、主体、到账日期和凭证。'],
            ['后续影响', '保存后生成收款流水，按费用项拆分进入确收、应收冲减或代收代付。']
        ],
        primary: '保存收款'
    },
    'payment-detail': {
        title: '收款流水详情',
        desc: '展示原始流水、匹配对象、确认状态、分配明细和操作日志。',
        rows: [
            ['流水信息', 'SK20260517001 / 微信支付 / 瀚联教育-微信商户 / 已自动确认。'],
            ['关联对象', '订单 D20260517001，已同步订单财务详情。'],
            ['分配明细', '培训费 ¥4,700，鉴定费 ¥300，资料服务费 ¥300。']
        ],
        primary: '查看关联财务详情'
    },
    'payment-match': {
        title: '匹配收款',
        desc: '将待匹配流水绑定到订单、合同或应收账单。',
        rows: [
            ['待匹配流水', 'BANK20260517031 / 重庆XX物业有限公司 / ¥58,000。'],
            ['推荐对象', 'HT-2026-001 尾款应收；匹配置信度 82%。'],
            ['处理规则', '允许部分匹配，未分配余额继续保留在该流水下。']
        ],
        primary: '确认匹配'
    },
    'payment-split': {
        title: '拆分流水',
        desc: '用于一笔对公流水拆分匹配多个应收账单或合同分期。',
        rows: [
            ['流水金额', 'BANK20260516018，到账 ¥120,000。'],
            ['已分配', 'AR2026050007 已分配 ¥80,000。'],
            ['待分配', '剩余 ¥40,000，可继续选择合同应收或转入暂收。']
        ],
        primary: '保存拆分'
    },
    'payment-rebind': {
        title: '重绑流水',
        desc: '用于支付错订单、错合同、未知付款方等异常流水的人工兜底。',
        rows: [
            ['原识别结果', '未识别或错绑合同，暂不进入交付和确收。'],
            ['重绑对象', '搜索订单号、合同号、应收账单号或学员手机号。'],
            ['审计要求', '需填写重绑原因，并记录操作人、时间、原对象和新对象。']
        ],
        primary: '提交重绑'
    },
    'payment-reject': {
        title: '驳回异常流水',
        desc: '用于非业务收款、重复流水、测试流水等不进入财务业务链路的处理。',
        rows: [
            ['处理结果', '流水标记为已驳回，不生成收款单、不影响应收和确收。'],
            ['必填说明', '需要填写驳回原因，并上传必要凭证。']
        ],
        primary: '确认驳回'
    },
    'revenue-scan': {
        title: '执行自动扫描',
        desc: '按 SKU/产品规则和教务节点扫描可确收明细。',
        rows: [
            ['扫描范围', '支付成功订单、合同服务进度、考试/课程节点。'],
            ['规则来源', 'SKU 财务属性、产品覆盖规则、订单快照。'],
            ['产出结果', '可自动确收、待人工确收、规则异常三类清单。']
        ],
        primary: '开始扫描'
    },
    'revenue-batch': {
        title: '批量确收',
        desc: '对符合规则且无异常的收入明细进行批量确认。',
        rows: [
            ['本次范围', '仅处理勾选或当前筛选下的可自动确收记录。'],
            ['排除规则', '代收代付、退款中、转班处理中、规则异常不参与批量确收。'],
            ['确认结果', '生成收入确认记录，并回写订单/合同财务详情。']
        ],
        primary: '确认批量确收'
    },
    'revenue-confirm': {
        title: '手动确收',
        desc: '用于规则无法自动判断或需要财务人工确认的收入确认场景。',
        rows: [
            ['确收对象', '订单/SKU 费用项或合同服务阶段。'],
            ['确收金额', '默认取可确收金额，可按规则范围内调整。'],
            ['确认依据', '需记录教务节点、交付证明或财务说明。']
        ],
        primary: '提交确收'
    },
    'revenue-reason': {
        title: '查看待确收原因',
        desc: '解释该费用项为何尚未进入自动确收。',
        rows: [
            ['当前节点', '已收款，但考试日期未到达或课程未关闭。'],
            ['缺失条件', '教务生命周期节点未完成，或 SKU 规则未配置。'],
            ['下一步', '等待节点回写，或进入人工确收。']
        ],
        primary: '知道了'
    },
    'revenue-detail': {
        title: '收入确认详情',
        desc: '展示确收规则、确收金额、关联费用项和历史调整。',
        rows: [
            ['费用来源', '订单快照中的 SKU 财务属性。'],
            ['确收规则', '支付即确收 / 入围后确收 / 考试日期后确收 / 课程结束后确收。'],
            ['审计记录', '记录每次确收、撤销、重算和人工说明。']
        ],
        primary: '查看关联订单'
    },
    'revenue-revoke': {
        title: '撤销确收',
        desc: '用于退款、转班、误确认等场景下撤回收入确认。',
        rows: [
            ['撤销影响', '生成负向确收记录，不直接删除历史。'],
            ['关联处理', '如涉及退款或转班，需同步进入财务异常工作台。'],
            ['必填原因', '撤销原因将进入财务审计日志。']
        ],
        primary: '提交撤销'
    },
    'revenue-exception': {
        title: '处理确收异常',
        desc: '处理规则缺失、金额不一致、交付节点冲突等异常。',
        rows: [
            ['异常来源', 'SKU 财务规则缺失或订单快照金额与收款分配不一致。'],
            ['处理方式', '补充规则、人工确收、转财务异常或退回业务修改。'],
            ['结果回写', '处理后更新确收表状态和订单财务详情。']
        ],
        primary: '保存处理'
    },
    'appraisal-create': {
        title: '生成代付批次',
        desc: '按工种、考试批次、入围名单和订单鉴定费状态生成代付批次。',
        rows: [
            ['生成范围', '已收鉴定费、未代付、未退款、未转班处理中。'],
            ['防重规则', '同一学员同一考试批次只允许进入一个有效代付批次。'],
            ['后续动作', '批次生成后可提交审批，通过后确认付款。']
        ],
        primary: '生成批次'
    },
    'appraisal-members': {
        title: '代付名单',
        desc: '查看批次内学员、订单、考试批次和鉴定费金额。',
        rows: [
            ['名单来源', '考试报名管理和工种生命周期。'],
            ['费用来源', '订单财务快照中的鉴定费费用项。'],
            ['异常提示', '退款中、重复报名、金额缺失会进入异常名单。']
        ],
        primary: '导出名单'
    },
    'appraisal-submit': {
        title: '提交代付审批',
        desc: '将代付批次提交飞书或系统内审批，审批结果回写财务。',
        rows: [
            ['审批材料', '批次汇总、人员名单、金额合计、考试批次。'],
            ['审批人', '财务主管 / 校区负责人，按金额和主体配置。'],
            ['回写状态', '审批中、已通过、已驳回。']
        ],
        primary: '提交审批'
    },
    'appraisal-approval': {
        title: '审批进度',
        desc: '展示代付批次审批节点、审批意见和当前处理人。',
        rows: [
            ['当前节点', '财务主管审批中。'],
            ['审批单号', 'FS-20260515-019。'],
            ['后续动作', '审批通过后进入待付款，驳回后可修改名单重新提交。']
        ],
        primary: '查看审批单'
    },
    'appraisal-pay': {
        title: '确认付款',
        desc: '记录鉴定费实际代付信息，并回写订单代付状态。',
        rows: [
            ['付款信息', '付款账户、付款时间、付款金额、凭证号。'],
            ['批次影响', '批次状态更新为已付款，名单内订单同步更新。'],
            ['财务口径', '代收代付不计入收入，只记录资金往来。']
        ],
        primary: '确认已付款'
    },
    'appraisal-upload': {
        title: '上传付款凭证',
        desc: '补充银行回单或支付截图，供审计和后续对账使用。',
        rows: [
            ['凭证要求', '支持图片/PDF，需对应批次和付款金额。'],
            ['归档位置', '代付批次详情、订单财务详情和操作日志。']
        ],
        primary: '上传凭证'
    },
    'receivable-create': {
        title: '新增应收',
        desc: '用于合同分期、垫资鉴定费、C 端特殊欠款等人工应收。',
        rows: [
            ['来源对象', '合同、订单、项目或手工创建。'],
            ['账单字段', '付款方、应收金额、到期日、负责人、账龄规则。'],
            ['生成后续', '进入应收列表，可催收、匹配收款、关闭或转异常。']
        ],
        primary: '保存应收'
    },
    'receivable-match': {
        title: '匹配应收收款',
        desc: '将收款流水分配到指定应收账单并冲减未收金额。',
        rows: [
            ['应收账单', 'AR2026050007，未收 ¥100,000。'],
            ['可匹配流水', 'BANK20260516018，未分配 ¥40,000。'],
            ['处理结果', '更新已收金额、未收金额和账龄状态。']
        ],
        primary: '确认匹配'
    },
    'receivable-collect': {
        title: '催收记录',
        desc: '记录电话、微信、短信、企业财务沟通等催收动作。',
        rows: [
            ['催收对象', '付款方和业务负责人。'],
            ['沟通记录', '催收方式、承诺付款日期、下一次跟进时间。'],
            ['提醒机制', '逾期或承诺日期未付款时进入待办提醒。']
        ],
        primary: '保存催收'
    },
    'receivable-detail': {
        title: '应收账单详情',
        desc: '展示来源、分期、收款、催收、开票和异常处理记录。',
        rows: [
            ['账单来源', 'B 端合同尾款 / 垫资鉴定费 / C 端订单补缴。'],
            ['收款进度', '应收、已收、未收、账龄和逾期状态。'],
            ['关联入口', '合同财务页、收款流水、发票台账。']
        ],
        primary: '查看来源对象'
    },
    'receivable-close': {
        title: '关闭应收',
        desc: '用于坏账、合同变更、人工核销等不再追收场景。',
        rows: [
            ['关闭影响', '应收状态变为已关闭，不再进入催收和账龄统计。'],
            ['审批要求', '关闭金额超过阈值时需要财务主管审批。'],
            ['审计要求', '保留关闭原因、附件和操作日志。']
        ],
        primary: '提交关闭'
    },
    'invoice-approve': {
        title: '开票审批',
        desc: '处理提前开票、超可开票金额、红冲等需要审批的申请。',
        rows: [
            ['审批原因', '本次开票金额超过当前已收可开票余额。'],
            ['审批材料', '合同/订单信息、已收金额、申请金额、业务说明。'],
            ['审批结果', '通过后进入待开票，驳回后回到申请人修改。']
        ],
        primary: '查看审批进度'
    },
    'invoice-issue': {
        title: '登记开票',
        desc: '一期先人工录入发票号和开票信息，预留三方开票接口。',
        rows: [
            ['开票信息', '发票号码、开票日期、开票主体、税率、附件。'],
            ['金额校验', '累计开票金额不能超过订单/合同允许开票金额。'],
            ['回写对象', '订单财务详情、合同财务页、应收账单。']
        ],
        primary: '确认开票'
    },
    'invoice-detail': {
        title: '发票详情',
        desc: '展示开票申请、审批记录、发票号码、红冲记录和关联对象。',
        rows: [
            ['关联对象', '合同 HT-2026-001 或订单 D20260517001。'],
            ['开票金额', '支持部分开票、提前开票和红冲后重开。'],
            ['审计记录', '申请、审批、开票、红冲均保留日志。']
        ],
        primary: '查看关联财务页'
    },
    'invoice-red': {
        title: '红冲/作废',
        desc: '对已开票记录发起红冲或作废处理。',
        rows: [
            ['处理方式', '红冲、作废或重新开票。'],
            ['影响范围', '恢复可开票余额，生成负向发票记录。'],
            ['必填原因', '需填写原因并上传相关凭证。']
        ],
        primary: '提交红冲'
    },
    'invoice-exception': {
        title: '处理发票异常',
        desc: '处理抬头缺失、税号错误、金额超限、接口失败等异常。',
        rows: [
            ['异常来源', '申请信息不完整或开票规则校验失败。'],
            ['处理动作', '补充信息、退回申请、转审批或关闭异常。']
        ],
        primary: '保存处理'
    },
    'contract-paycode': {
        title: '合同支付码',
        desc: '为企业合同生成个人扫码缴费入口，个人付款归集到合同。',
        rows: [
            ['适用场景', '企业统一合同下，学员个人扫码支付培训费或自付部分。'],
            ['展示信息', '企业名称、合同名称、服务项目、应缴金额、有效期。'],
            ['异常兜底', '支付错合同进入财务异常，不直接进入交付。']
        ],
        primary: '生成支付码'
    },
    'contract-plan': {
        title: '新增收款计划',
        desc: '为 B 端合同配置阶段、金额、到期日和应收生成规则。',
        rows: [
            ['计划类型', '首款、尾款、按批次、按人数、按服务节点。'],
            ['生成应收', '保存后可自动生成一条或多条应收账单。'],
            ['负责人', '默认取合同负责人，可指定财务跟进人。']
        ],
        primary: '保存计划'
    },
    'contract-plan-detail': {
        title: '收款计划详情',
        desc: '展示计划金额、已收金额、应收账单、收款流水和催收记录。',
        rows: [
            ['计划状态', '已结清、部分收款、逾期或关闭。'],
            ['关联应收', '每个计划可关联一个或多个应收账单。'],
            ['后续动作', '匹配收款、催收、发起开票或关闭计划。']
        ],
        primary: '查看应收账单'
    },
    'contract-personal-detail': {
        title: '个人缴费详情',
        desc: '展示学员扫码支付形成的个人订单和合同归集关系。',
        rows: [
            ['个人订单', 'D-B202605001，已支付 ¥1,200。'],
            ['归集合同', 'HT-2026-001，计入合同已收款。'],
            ['交付状态', '支付成功后进入教务交付名单。']
        ],
        primary: '查看个人订单'
    },
    'contract-remind': {
        title: '发送缴费提醒',
        desc: '对未完成扫码缴费的学员发送提醒并记录跟进。',
        rows: [
            ['提醒方式', '短信、微信或企业联系人转发。'],
            ['提醒内容', '合同名称、应缴金额、支付码有效期。'],
            ['记录沉淀', '写入合同财务页的个人缴费归集记录。']
        ],
        primary: '发送提醒'
    },
    'order-snapshot': {
        title: '订单财务快照',
        desc: '展示下单时锁定的产品、SKU、费用项、优惠分摊和财务规则。',
        rows: [
            ['快照意义', '后续 SKU 配置变化不影响历史订单口径。'],
            ['费用项', '培训费、鉴定费、资料服务费分别记录性质和确收规则。'],
            ['规则来源', '产品配置、SKU 财务属性和订单优惠分摊。']
        ],
        primary: '查看 SKU 来源'
    },
    'order-confirm': {
        title: '订单手动确收',
        desc: '对订单费用项进行人工收入确认。',
        rows: [
            ['可确收金额', '培训费剩余 ¥2,200。'],
            ['确认依据', '考试节点、课程完成证明或财务主管说明。'],
            ['影响范围', '生成收入确认记录，并更新订单确收状态。']
        ],
        primary: '提交确收'
    },
    'order-adjustment': {
        title: '发起转班/补缴',
        desc: '跳转到财务异常工作台，处理转班差价、补缴和权益变更。',
        rows: [
            ['原订单', 'D20260517001，带入学员、产品、SKU 和已收金额。'],
            ['处理类型', '转班、升班、降班、补缴或退款。'],
            ['后续影响', '可能生成补缴应收、退款申请或负向确收。']
        ],
        primary: '进入财务异常'
    },
    'order-invoice': {
        title: '订单开票',
        desc: '按订单可开票费用项发起开票申请，代收代付不允许开票。',
        rows: [
            ['可开票金额', '培训费和资料服务费，排除鉴定费。'],
            ['开票限制', '累计开票不能超过已收或审批通过的提前开票金额。'],
            ['后续去向', '进入发票管理列表和订单财务详情。']
        ],
        primary: '发起开票'
    },
    'order-refund': {
        title: '发起退款',
        desc: '进入财务异常工作台，处理退款金额、权益回收和确收冲销。',
        rows: [
            ['退款对象', '订单 D20260517001。'],
            ['校验内容', '已开课、已核销、已确收、已代付鉴定费。'],
            ['处理结果', '生成退款单、负向流水和必要审批。']
        ],
        primary: '进入退款处理'
    },
    'adjustment-create': {
        title: '新增财务异常',
        desc: '统一创建退款、补缴、转班差价、流水重绑等人工兜底单据。',
        rows: [
            ['处理类型', '退款、补缴、转班/转产品、错绑流水、历史补录。'],
            ['带入对象', '订单、合同、应收账单或收款流水。'],
            ['处理要求', '必须记录原因、影响金额、业务处理人和财务处理人。']
        ],
        primary: '创建单据'
    },
    'adjustment-detail': {
        title: '财务异常详情',
        desc: '展示异常来源、金额影响、处理步骤、审批记录和回写结果。',
        rows: [
            ['异常来源', '订单/合同/应收/流水中的任一业务对象。'],
            ['金额影响', '补缴应收、退款金额、确收冲销、代付撤销等。'],
            ['回写范围', '订单财务详情、收款流水、收入确认表、应收账款和操作日志。']
        ],
        primary: '查看来源对象'
    },
    'adjustment-approve': {
        title: '提交异常审批',
        desc: '退款、关闭应收、负向确收等关键动作需要审批后生效。',
        rows: [
            ['审批范围', '退款、坏账关闭、大额补录、跨合同重绑。'],
            ['审批材料', '来源对象、金额计算、业务说明、附件凭证。'],
            ['结果回写', '审批通过后执行财务动作，驳回后回到待处理。']
        ],
        primary: '提交审批'
    },
    'adjustment-finish': {
        title: '完成异常处理',
        desc: '确认补缴、退款、重绑或转班差价已经处理完成。',
        rows: [
            ['处理结果', '生成新应收、退款流水、重绑记录或收入冲销记录。'],
            ['校验要求', '金额平衡、状态回写、审批完成、日志完整。'],
            ['关闭条件', '相关单据均已完成且无未处理异常。']
        ],
        primary: '确认完成'
    },
    'rule-translate': {
        title: '规则翻译与校验',
        desc: '将用户自然语言变更翻译为标准 Markdown 规则片段，并生成结构化执行配置预览。',
        rows: [
            ['输入来源', '用户自然语言追加规则，保留原文和提交人。'],
            ['透明过程', '展示意图识别、范围提取、条件动作、冲突校验，过程不可编辑。'],
            ['保存结果', '生成规则草稿，不直接影响生产；审批后按生效时间启用。']
        ],
        primary: '保存草稿'
    },
    'rule-publish': {
        title: '提交规则发布',
        desc: '规则发布必须经过格式校验、冲突校验、生效时间设置和审批。',
        rows: [
            ['版本策略', '已生效版本不可覆盖，发布即生成新版本。'],
            ['生效时间', '可立即生效或定时生效；建议财务规则按自然月生效。'],
            ['历史保护', '历史单据继续使用规则快照，不自动重算。']
        ],
        primary: '提交审批'
    },
    'rule-compare': {
        title: '规则版本对比',
        desc: '对比两个规则版本的 Markdown 原文、结构化配置和影响范围。',
        rows: [
            ['对比内容', '规则原文 diff、适用范围变化、生效时间变化。'],
            ['影响评估', '统计可能影响的新订单、合同、应收、发票申请。'],
            ['风险提示', '同范围生效时间重叠、费用性质冲突、代收代付误计收入。']
        ],
        primary: '查看差异'
    },
    'rule-history': {
        title: '历史规则版本',
        desc: '查看已生效、已失效和已废弃的规则版本，保留 Markdown 原文和审批记录。',
        rows: [
            ['归档内容', 'Markdown 原文、md_hash、编译配置、审批记录。'],
            ['引用单据', '可查看哪些订单、合同、应收、发票仍引用该版本。'],
            ['回滚方式', '回滚不是覆盖历史，而是发布一个恢复旧内容的新版本。']
        ],
        primary: '查看归档'
    },
    'rule-snapshot': {
        title: '规则快照引用',
        desc: '查看当前规则版本已被哪些钱相关单据引用。',
        rows: [
            ['订单快照', '订单创建/支付成功时保存费用项规则。'],
            ['合同快照', '收款计划生成时保存合同财务规则。'],
            ['执行日志', '每次确收、开票、代付都记录 snapshot_id。']
        ],
        primary: '查看单据'
    },
    'initial-template': {
        title: '下载导入模板',
        desc: '按数据对象下载模板，避免历史数据混在一个表里无法校验。',
        rows: [
            ['模板类型', '历史订单、收款流水、应收欠款、发票台账、鉴定费状态。'],
            ['字段要求', '保留原系统编号、金额、收款主体、业务对象和凭证。'],
            ['导入原则', '先进入暂存区，校验通过后再锁定为期初数据。']
        ],
        primary: '下载模板'
    },
    'initial-import': {
        title: '新建导入批次',
        desc: '上传历史数据并进入字段映射、规则试算和异常清洗流程。',
        rows: [
            ['上传模板', '使用期初导入 Excel 模板，保留原系统单据号和所有金额字段。'],
            ['字段预览', '上传后先展示 Excel 原字段、系统映射字段、必填规则和解析状态。'],
            ['锁定条件', '正常数据可确认入库，异常数据单独下载 Excel 后人工处理。']
        ],
        primary: '上传文件'
    },
    'initial-revalidate': {
        title: '重新校验导入数据',
        desc: '按最新字段映射和财务规则重新检查暂存区数据，不改变正式财务数据。',
        rows: [
            ['校验范围', '字段必填、金额平衡、重复单据、客户/产品/SKU/合同匹配。'],
            ['校验结果', '逐行标记通过、警告或阻断，并展示异常原因。'],
            ['处理去向', '正常数据保留在可入库队列，异常数据进入单独 Excel 下载。']
        ],
        primary: '开始校验'
    },
    'initial-clean': {
        title: '处理导入异常',
        desc: '处理历史数据中的金额不平、发票缺关联对象、鉴定费状态缺失等异常。',
        rows: [
            ['异常类型', '订单金额不平、重复收款、发票缺订单、代付状态缺失。'],
            ['处理方式', '补字段、人工匹配、转财务异常、标记暂不导入或下载异常 Excel 人工处理。'],
            ['留痕要求', '所有清洗动作写入导入日志，保留原始 Excel 行号和异常原因。']
        ],
        primary: '保存处理'
    },
    'initial-detail': {
        title: '导入批次详情',
        desc: '展示批次文件、字段映射、校验结果、异常清单和锁定记录。',
        rows: [
            ['文件信息', '模板类型、记录数、金额合计、上传人。'],
            ['校验结果', '通过、警告、阻断异常分别展示。'],
            ['数据去向', '订单、收款、应收、发票、代付历史。']
        ],
        primary: '查看明细'
    },
    'initial-confirm': {
        title: '确认期初数据',
        desc: '财务确认后锁定期初数据，生成历史规则快照和导入审计记录。',
        rows: [
            ['确认影响', '生成应收账龄、发票历史、代付历史和订单财务状态。'],
            ['锁定规则', '锁定后不允许直接改源数据，需走调整单。'],
            ['审批要求', '大额欠款和异常豁免需要财务主管确认。']
        ],
        primary: '确认锁定'
    },
    'initial-confirm-normal': {
        title: '确认正常数据入库',
        desc: '仅将校验通过的正常数据写入正式期初数据，异常数据继续留在异常包中，不进入正式财务口径。',
        rows: [
            ['入库范围', '本批 4,774 条正常数据，阻断和警告异常不入库。'],
            ['生成结果', '订单财务状态、收款流水、应收账龄、发票历史和鉴定费代付历史。'],
            ['审计要求', '记录模板版本、原始文件、操作者、确认时间和导入批次号。']
        ],
        primary: '确认入库'
    },
    'supplier-cost-create': {
        title: '新增供应商成本',
        desc: '人工录入或补录无法自动识别的供应商/项目成本。',
        rows: [
            ['关联对象', '订单、合同、项目、批次或供应商付款单。'],
            ['成本信息', '成本类型、数量、单价、金额、付款状态。'],
            ['口径影响', '进入项目利润报表，不改变订单收入快照。']
        ],
        primary: '保存成本'
    },
    'supplier-cost-detail': {
        title: '供应商成本详情',
        desc: '展示成本来源、价格版本、归集对象、付款状态和利润报表引用。',
        rows: [
            ['规则来源', '供应商服务价格版本或人工成本单。'],
            ['归集口径', '按项目、合同、批次、SKU 或学员归集。'],
            ['后续影响', '进入成本台账和项目利润报表。']
        ],
        primary: '查看来源'
    },
    'supplier-cost-approval': {
        title: '供应商付款审批',
        desc: '供应商付款和大额成本确认需要走审批并保留凭证。',
        rows: [
            ['审批材料', '供应商、服务内容、数量单价、合同或批次证明。'],
            ['审批结果', '通过后进入待付款，驳回后退回成本单。'],
            ['日志要求', '审批结果回写成本台账和操作日志。']
        ],
        primary: '查看审批'
    },
    'supplier-create': {
        title: '新增供应商',
        desc: '维护供应商基础资料、服务范围、结算方式和默认联系人。',
        rows: [
            ['供应商类型', '外培课程、场地、鉴定站、服务商、其他。'],
            ['结算信息', '收款账户、开票信息、合同有效期。'],
            ['适用范围', '可绑定 SKU、项目类型、校区或工种。']
        ],
        primary: '保存供应商'
    },
    'supplier-service-create': {
        title: '新增可供商品/服务',
        desc: '在供应商详情中维护该供应商可提供的商品或服务，并设置适用业务范围。',
        rows: [
            ['服务信息', '商品/服务名称、类型、适用业务、可关联 SKU 或项目类型。'],
            ['供应价格', '计价单位、单价、最低数量、价格版本和生效时间。'],
            ['后续影响', '新服务生效后可用于交付批次生成结算单。']
        ],
        primary: '保存服务'
    },
    'supplier-price': {
        title: '供应商服务价格',
        desc: '维护供应商价格版本，按生效时间生成后续成本单。',
        rows: [
            ['价格字段', '服务项、适用范围、单位、单价、最低数量。'],
            ['版本策略', '新价格从生效时间后使用，历史成本继续按历史价格。'],
            ['审批要求', '价格上调或大额服务需要审批。']
        ],
        primary: '保存价格'
    },
    'supplier-detail': {
        title: '供应商详情',
        desc: '查看供应商档案、合同、服务价格、成本台账和付款记录。',
        rows: [
            ['档案信息', '统一社会信用代码、联系人、账户、开票资料。'],
            ['服务价格', '各服务项价格版本和适用范围。'],
            ['历史合作', '关联项目、批次、成本和付款记录。']
        ],
        primary: '查看档案'
    },
    'supplier-renew': {
        title: '供应商续签',
        desc: '处理即将到期供应商合同，生成新价格版本和合作期限。',
        rows: [
            ['续签内容', '合同有效期、服务范围、价格变化。'],
            ['影响范围', '仅影响新生效时间后的成本单。'],
            ['审批要求', '价格变化和合同条款变化需审批。']
        ],
        primary: '发起续签'
    },
    'supplier-contract-create': {
        title: '新增供应商合同',
        desc: '归档与供应商签订的框架协议、补充协议或专项服务合同。',
        rows: [
            ['合同信息', '合同编号、名称、供应商、服务范围、签订主体、有效期。'],
            ['结算条款', '结算周期、对账方式、付款条件、发票要求。'],
            ['价格关系', '可关联一个或多个供应价格版本，合同变更后新价格需重新生效。']
        ],
        primary: '保存合同'
    },
    'supplier-contract-detail': {
        title: '供应商合同详情',
        desc: '查看合同原文、服务范围、价格条款、结算周期、附件和续签记录。',
        rows: [
            ['合同状态', '有效、即将到期、已过期、已终止。'],
            ['关联服务', '线下实操场地、企业包场、教材配送等可供服务。'],
            ['风险提醒', '合同到期、附件缺失、价格未审批会进入供应链待办。']
        ],
        primary: '查看合同'
    },
    'settlement-create': {
        title: '新增供应商结算单',
        desc: '按交付结果、供应价格和合同条款生成供应商结算单。',
        rows: [
            ['来源对象', '订单、项目、合同、交付批次、考试批次或人工补录。'],
            ['结算金额', '数量、单位、价格版本、应结金额、税率和备注。'],
            ['业务影响', '供应链确认后进入财务付款和项目成本口径。']
        ],
        primary: '生成结算单'
    },
    'settlement-detail': {
        title: '供应商结算详情',
        desc: '展示结算单来源、数量单价、合同价格、对账记录、审批和付款状态。',
        rows: [
            ['结算来源', '交付批次、项目、订单或合同。'],
            ['价格快照', '绑定当时的供应价格版本和供应商合同。'],
            ['财务引用', '确认后进入项目利润报表，付款信息回写财务流水。']
        ],
        primary: '查看详情'
    },
    'settlement-reconcile': {
        title: '供应商对账',
        desc: '供应链与供应商核对服务数量、价格版本、应结金额和异常差异。',
        rows: [
            ['核对内容', '交付数量、单价、合同、扣减、补差、异常说明。'],
            ['差异处理', '差异需生成调整行，保留原始结算依据。'],
            ['完成结果', '对账通过后进入审批或待付款。']
        ],
        primary: '确认对账'
    },
    'settlement-approve': {
        title: '结算审批',
        desc: '对大额结算、价格异常、缺合同或超合同范围的结算进行审批。',
        rows: [
            ['审批材料', '供应商、合同、服务明细、数量单价、交付证明。'],
            ['审批结果', '通过后进入待付款，驳回后退回供应链修正。'],
            ['审计要求', '审批意见、附件和金额变更写入操作日志。']
        ],
        primary: '查看审批'
    },
    'settlement-pay': {
        title: '供应商付款',
        desc: '财务依据已审批结算单完成付款并回写付款凭证。',
        rows: [
            ['付款信息', '付款账户、收款账户、付款金额、付款日期和凭证号。'],
            ['状态回写', '结算单更新为已付款，付款流水可在财务流水中追踪。'],
            ['成本口径', '已确认结算金额进入项目成本，付款状态用于现金流。']
        ],
        primary: '确认付款'
    },
    'profit-detail': {
        title: '项目利润详情',
        desc: '查看项目实收、确收、应收、开票、成本和毛利拆分。',
        rows: [
            ['收入口径', '以确收收入作为毛利收入口径，实收用于现金流。'],
            ['成本来源', '供应链结算单、人工成本单、项目杂费。'],
            ['异常提示', '高成本率、未归集成本、应收逾期会标记风险。']
        ],
        primary: '查看项目'
    },
    'profit-allocation': {
        title: '成本分摊处理',
        desc: '将无法自动归属的场地、师资或项目杂费分摊到项目/批次。',
        rows: [
            ['分摊对象', '项目、合同、批次、学员或 SKU。'],
            ['分摊方法', '按人数、课时、收入比例或人工指定。'],
            ['审计要求', '保留分摊前后金额和处理原因。']
        ],
        primary: '保存分摊'
    },
    'export': {
        title: '导出数据',
        desc: '按当前筛选条件导出列表数据，导出动作写入操作日志。',
        rows: [
            ['导出范围', '当前列表筛选结果。'],
            ['导出字段', '页面主表字段、状态字段和关联对象编号。'],
            ['权限控制', '财务敏感数据导出需要权限校验。']
        ],
        primary: '确认导出'
    }
};

function financeRenderRows(rows) {
    return (rows || []).map(([label, value]) => `
        <div style="display:grid;grid-template-columns:92px 1fr;gap:12px;padding:10px 0;border-bottom:1px solid #f0f0f0;">
            <div style="color:#64748b;font-size:13px;">${label}</div>
            <div style="font-size:13px;line-height:1.6;color:#1f2937;">${value}</div>
        </div>
    `).join('');
}

function financeActionMode(key) {
    if (key === 'rule-translate') return 'rule-editor';
    if (key === 'rule-compare') return 'rule-compare';
    if (key === 'rule-publish') return 'publish';
    if (key === 'export') return 'export';
    if (key.includes('import') || key.includes('upload') || key.includes('template') || key.startsWith('initial-')) return 'import';
    if (key.includes('approve') || key.includes('approval') || key.includes('submit') || key.includes('confirm')) return 'approval';
    if (key.includes('match') || key.includes('split') || key.includes('rebind') || key.includes('reconcile') || key.includes('allocation')) return 'matching';
    if (key.includes('detail') || key.includes('snapshot') || key.includes('history') || key.includes('reason')) return 'detail';
    if (key.startsWith('settlement-')) return 'settlement';
    if (key.startsWith('supplier-')) return 'supplier';
    if (key.startsWith('invoice-')) return 'invoice';
    if (key.startsWith('payment-')) return 'payment';
    if (key.startsWith('revenue-')) return 'revenue';
    if (key.startsWith('appraisal-')) return 'appraisal';
    if (key.startsWith('receivable-')) return 'receivable';
    if (key.startsWith('adjustment-') || key.startsWith('order-') || key.startsWith('contract-')) return 'form';
    return 'form';
}

function financeRenderSummaryCards(template) {
    return (template.rows || []).slice(0, 3).map(([label, value]) => `
        <div class="prototype-summary-card">
            <div class="prototype-summary-label">${label}</div>
            <div class="prototype-summary-value">${value}</div>
        </div>
    `).join('');
}

function financeRenderFormFields(template) {
    return (template.rows || []).map(([label, value]) => `
        <label class="prototype-field">
            <span>${label}</span>
            <input value="${value}" readonly>
        </label>
    `).join('');
}

function financeRenderDetailTable(template) {
    return `
        <table class="prototype-mini-table">
            <thead><tr><th>字段</th><th>当前值/说明</th><th>去向</th></tr></thead>
            <tbody>
                ${(template.rows || []).map(([label, value]) => `<tr><td>${label}</td><td>${value}</td><td>进入详情记录和操作日志</td></tr>`).join('')}
            </tbody>
        </table>
    `;
}

function financeRenderNotice(template, icon = 'bi-info-circle') {
    return `
        <div class="prototype-notice">
            <i class="bi ${icon}"></i>
            <div>${template.desc}</div>
        </div>
    `;
}

function financeRenderRuleEditor(template) {
    return `
        ${financeRenderNotice(template, 'bi-stars')}
        <div class="prototype-rule-grid">
            <div class="prototype-code-panel">
                <div class="prototype-panel-title">自然语言原文</div>
                <textarea readonly>新增规则：从 2026-06-01 起，消操中级线下实操服务在课程关闭后确认收入；鉴定费仍作为代收代付，不计入收入。</textarea>
            </div>
            <div class="prototype-code-panel">
                <div class="prototype-panel-title">翻译后的 Markdown</div>
                <pre>## 收入确认规则
- 适用范围：消操中级 / 线下实操服务
- 生效时间：2026-06-01 00:00
- 确收节点：课程关闭后
- 费用性质：营收</pre>
            </div>
            <div class="prototype-code-panel">
                <div class="prototype-panel-title">结构化配置预览</div>
                <pre>{
  "effectiveAt": "2026-06-01",
  "skuType": "offline_practice",
  "confirmEvent": "course_closed",
  "revenueIncluded": true
}</pre>
            </div>
        </div>
        <div class="prototype-checklist">
            <span><i class="bi bi-check2-circle"></i> 费用性质无冲突</span>
            <span><i class="bi bi-check2-circle"></i> 生效时间已设置</span>
            <span><i class="bi bi-exclamation-triangle"></i> 需财务主管审批后生效</span>
        </div>
    `;
}

function financeRenderRuleCompare(template) {
    return `
        ${financeRenderNotice(template, 'bi-files')}
        <div class="prototype-compare-grid">
            <div class="prototype-code-panel">
                <div class="prototype-panel-title">当前版本 v2026.05</div>
                <pre>- 线下实操：支付即确收
- 鉴定费：代收代付
- 资料费：支付即确收</pre>
            </div>
            <div class="prototype-code-panel">
                <div class="prototype-panel-title">拟发布版本 v2026.06</div>
                <pre>+ 线下实操：课程关闭后确收
  鉴定费：代收代付
  资料费：支付即确收
 生效时间：2026-06-01</pre>
            </div>
        </div>
        <div class="prototype-impact-row">
            <div><strong>影响范围</strong><span>预计影响 6 月 1 日后新订单 428 单</span></div>
            <div><strong>风险</strong><span>不影响历史订单快照</span></div>
            <div><strong>审批</strong><span>需财务主管 + 业务负责人确认</span></div>
        </div>
    `;
}

function financeRenderImport(template) {
    return `
        ${financeRenderNotice(template, 'bi-cloud-arrow-up')}
        <div class="prototype-import-layout">
            <div class="prototype-upload-box">
                <i class="bi bi-file-earmark-arrow-up"></i>
                <strong>拖拽文件或选择模板上传</strong>
                <span>支持 Excel / CSV / PDF 凭证，先进入暂存区校验</span>
                <button class="btn btn-sm btn-primary">选择文件</button>
            </div>
            <div class="prototype-mapping-card">
                <div class="prototype-panel-title">字段映射与校验</div>
                <table class="prototype-mini-table">
                    <tbody>
                        <tr><td>原始流水号</td><td>bank_trade_no</td><td><span class="status-tag status-success">已匹配</span></td></tr>
                        <tr><td>付款方</td><td>payer_name</td><td><span class="status-tag status-success">已匹配</span></td></tr>
                        <tr><td>业务对象</td><td>order_or_contract</td><td><span class="status-tag status-warning">需确认</span></td></tr>
                    </tbody>
                </table>
            </div>
        </div>
        <div class="prototype-checklist">
            <span><i class="bi bi-check2-circle"></i> 重复校验</span>
            <span><i class="bi bi-check2-circle"></i> 金额平衡</span>
            <span><i class="bi bi-exclamation-triangle"></i> 异常进入清洗队列</span>
        </div>
    `;
}

function financeRenderApproval(template) {
    return `
        ${financeRenderNotice(template, 'bi-shield-check')}
        <div class="prototype-approval-flow">
            <div class="prototype-approval-step done"><i class="bi bi-person-check"></i><strong>发起</strong><span>经办人提交</span></div>
            <div class="prototype-approval-line"></div>
            <div class="prototype-approval-step active"><i class="bi bi-shield-lock"></i><strong>审核</strong><span>财务主管</span></div>
            <div class="prototype-approval-line"></div>
            <div class="prototype-approval-step"><i class="bi bi-check2-square"></i><strong>生效</strong><span>回写单据</span></div>
        </div>
        <div class="prototype-two-col">
            <div>
                <div class="prototype-panel-title">审批材料</div>
                ${financeRenderDetailTable(template)}
            </div>
            <label class="prototype-field">
                <span>审批意见/处理说明</span>
                <textarea readonly>请确认金额、合同/订单、规则版本和附件凭证。通过后将生成不可删除的审计记录。</textarea>
            </label>
        </div>
    `;
}

function financeRenderMatching(template) {
    return `
        ${financeRenderNotice(template, 'bi-diagram-3')}
        <div class="prototype-match-layout">
            <div class="prototype-source-card">
                <div class="prototype-panel-title">待处理对象</div>
                ${financeRenderRows(template.rows)}
            </div>
            <div class="prototype-candidate-list">
                <div class="prototype-panel-title">推荐匹配结果</div>
                <label><input type="radio" checked> HT-2026-001 / 尾款应收 / 匹配度 92%</label>
                <label><input type="radio"> D20260517001 / 订单收款 / 匹配度 81%</label>
                <label><input type="radio"> 转入暂收款，等待人工补充</label>
                <textarea readonly>处理原因：金额与付款方匹配，摘要包含合同尾款信息。</textarea>
            </div>
        </div>
    `;
}

function financeRenderDetail(template) {
    return `
        ${financeRenderNotice(template, 'bi-card-list')}
        <div class="prototype-summary-grid">${financeRenderSummaryCards(template)}</div>
        ${financeRenderDetailTable(template)}
        <div class="prototype-timeline">
            <div><strong>10:12</strong><span>系统读取规则快照并生成记录</span></div>
            <div><strong>10:16</strong><span>经办人查看详情并补充说明</span></div>
            <div><strong>10:18</strong><span>动作进入操作日志和审计链路</span></div>
        </div>
    `;
}

function financeRenderSupplier(template) {
    return `
        ${financeRenderNotice(template, 'bi-building')}
        <div class="prototype-two-col">
            <div>
                <div class="prototype-panel-title">供应商主数据</div>
                <div class="prototype-form-grid">${financeRenderFormFields(template)}</div>
            </div>
            <div>
                <div class="prototype-panel-title">合同/价格约束</div>
                <table class="prototype-mini-table">
                    <tbody>
                        <tr><td>合同状态</td><td>必须有效或待补充说明</td></tr>
                        <tr><td>价格版本</td><td>必须设置生效时间</td></tr>
                        <tr><td>结算去向</td><td>生成供应链结算单，不直接改财务报表</td></tr>
                    </tbody>
                </table>
            </div>
        </div>
    `;
}

function financeRenderSettlement(template) {
    return `
        ${financeRenderNotice(template, 'bi-receipt-cutoff')}
        <div class="prototype-settlement-head">
            <div><span>供应商</span><strong>重庆实操训练基地</strong></div>
            <div><span>结算周期</span><strong>2026-05</strong></div>
            <div><span>应结金额</span><strong>¥5,760</strong></div>
            <div><span>付款状态</span><strong>待付款</strong></div>
        </div>
        <table class="prototype-mini-table">
            <thead><tr><th>来源</th><th>数量</th><th>单价</th><th>金额</th><th>快照</th></tr></thead>
            <tbody>
                <tr><td>PX-2026-018 企业实操批次</td><td>32 人</td><td>¥180</td><td>¥5,760</td><td>PRICE-V2</td></tr>
                <tr><td>扣减/补差</td><td>0</td><td>-</td><td>¥0</td><td>无调整</td></tr>
            </tbody>
        </table>
        <div class="prototype-checklist">
            <span><i class="bi bi-check2-circle"></i> 合同有效</span>
            <span><i class="bi bi-check2-circle"></i> 价格快照已锁定</span>
            <span><i class="bi bi-clock"></i> 等待财务付款</span>
        </div>
    `;
}

function financeRenderExport(template) {
    return `
        ${financeRenderNotice(template, 'bi-download')}
        <div class="prototype-two-col">
            <div>
                <div class="prototype-panel-title">导出范围</div>
                <div class="prototype-checklist vertical">
                    <span><i class="bi bi-check-square"></i> 当前筛选条件</span>
                    <span><i class="bi bi-check-square"></i> 列表主字段</span>
                    <span><i class="bi bi-square"></i> 敏感字段脱敏</span>
                    <span><i class="bi bi-square"></i> 附件和凭证</span>
                </div>
            </div>
            <div>
                <div class="prototype-panel-title">导出审计</div>
                ${financeRenderRows(template.rows)}
            </div>
        </div>
    `;
}

function financeRenderForm(template, key) {
    const iconMap = {
        payment: 'bi-wallet2',
        revenue: 'bi-check2-circle',
        invoice: 'bi-receipt',
        appraisal: 'bi-bank',
        receivable: 'bi-hourglass-split',
        form: 'bi-ui-checks'
    };
    const mode = financeActionMode(key);
    return `
        ${financeRenderNotice(template, iconMap[mode] || 'bi-ui-checks')}
        <div class="prototype-two-col">
            <div>
                <div class="prototype-panel-title">业务表单</div>
                <div class="prototype-form-grid">${financeRenderFormFields(template)}</div>
            </div>
            <div>
                <div class="prototype-panel-title">影响和校验</div>
                <div class="prototype-checklist vertical">
                    <span><i class="bi bi-check2-circle"></i> 单据状态回写</span>
                    <span><i class="bi bi-check2-circle"></i> 金额平衡校验</span>
                    <span><i class="bi bi-clock-history"></i> 操作日志留痕</span>
                    <span><i class="bi bi-shield-lock"></i> 关键动作走审批</span>
                </div>
            </div>
        </div>
    `;
}

function financeRenderActionBody(key, template) {
    const mode = financeActionMode(key);
    if (mode === 'rule-editor') return financeRenderRuleEditor(template);
    if (mode === 'rule-compare') return financeRenderRuleCompare(template);
    if (mode === 'import') return financeRenderImport(template);
    if (mode === 'approval' || mode === 'publish') return financeRenderApproval(template);
    if (mode === 'matching') return financeRenderMatching(template);
    if (mode === 'detail') return financeRenderDetail(template);
    if (mode === 'supplier') return financeRenderSupplier(template);
    if (mode === 'settlement') return financeRenderSettlement(template);
    if (mode === 'export') return financeRenderExport(template);
    return financeRenderForm(template, key);
}

function financeModalWidth(mode) {
    return {
        'rule-editor': '1080px',
        'rule-compare': '960px',
        import: '920px',
        approval: '880px',
        publish: '880px',
        matching: '880px',
        detail: '860px',
        supplier: '900px',
        settlement: '900px',
        export: '760px'
    }[mode] || '820px';
}

function financeEnsureModal() {
    let modal = document.getElementById('financePrototypeModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'financePrototypeModal';
    modal.className = 'modal-overlay';
    modal.style.display = 'none';
    modal.innerHTML = `
        <div class="modal-content" style="max-width:680px;">
            <div class="modal-header">
                <div class="modal-title" id="financePrototypeTitle">财务操作</div>
                <button class="modal-close" onclick="financeCloseModal()">&times;</button>
            </div>
            <div class="modal-body" id="financePrototypeBody"></div>
            <div class="modal-footer">
                <button class="btn btn-secondary" onclick="financeCloseModal()">取消</button>
                <button class="btn btn-primary" id="financePrototypePrimary" onclick="financeCloseModal()">确认</button>
            </div>
        </div>
    `;
    modal.addEventListener('click', (event) => {
        if (event.target === modal) financeCloseModal();
    });
    document.body.appendChild(modal);
    return modal;
}

function financeAction(key) {
    const template = financeActionTemplates[key] || financeActionTemplates.export;
    const mode = financeActionMode(key);
    const modal = financeEnsureModal();
    const content = modal.querySelector('.modal-content');
    content.className = `modal-content prototype-modal prototype-modal-${mode}`;
    content.style.maxWidth = financeModalWidth(mode);
    document.getElementById('financePrototypeTitle').textContent = template.title;
    document.getElementById('financePrototypeBody').innerHTML = `
        ${financeRenderActionBody(key, template)}
        <div class="rule-source" style="margin-top:12px;">
            原型说明：不同业务动作采用不同弹窗结构，表达各自动作的字段、流程、校验和后续去向；研发实现时仍需按业务权限、审批和审计日志统一落表。
        </div>
    `;
    document.getElementById('financePrototypePrimary').textContent = template.primary || '确认';
    modal.style.display = 'flex';
}

function financeCloseModal() {
    const modal = document.getElementById('financePrototypeModal');
    if (modal) modal.style.display = 'none';
}

function financeTab(el, targetId) {
    const nav = el.closest('.tab-nav');
    if (nav) {
        nav.querySelectorAll('.tab-item').forEach(item => item.classList.remove('active'));
        el.classList.add('active');
    }
    if (!targetId) return;
    const target = document.getElementById(targetId);
    if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        target.style.boxShadow = '0 0 0 2px rgba(74, 144, 226, 0.18)';
        setTimeout(() => { target.style.boxShadow = ''; }, 900);
    }
}

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') financeCloseModal();
});

document.addEventListener('click', (event) => {
    const tab = event.target.closest('.tab-item');
    if (tab && !tab.getAttribute('onclick')) {
        financeTab(tab);
    }
});
