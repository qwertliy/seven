import PageHeader from "../../components/PageHeader";
import StatusTag from "../../components/StatusTag";
import "../../styles/common.css";
import "./index.css";

function LeadListPage() {
  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="线索列表"
        actions={
          <>
            <button className="btn btn-outline-secondary btn-sm">
              <i className="bi bi-download" /> 导出
            </button>
            <button className="btn btn-primary btn-sm">
              <i className="bi bi-plus-lg" /> 新增线索
            </button>
          </>
        }
      />

      <div className="prototype-stats-row">
        {[
          ["1,256", "全部线索"],
          ["156", "今日新增"],
          ["86", "待跟进"],
          ["234", "公海池"],
        ].map(([value, label]) => (
          <div key={label} className="prototype-stat-card">
            <div className="prototype-stat-value">{value}</div>
            <div className="prototype-stat-label">{label}</div>
          </div>
        ))}
      </div>

      <div className="prototype-tab-strip prototype-card">
        {["全部", "抖音", "小红书", "视频号", "微信", "转介绍", "线下"].map(
          (item, index) => (
            <div
              key={item}
              className={`prototype-tab-strip-item ${index === 0 ? "active" : ""}`}
            >
              {item}
            </div>
          ),
        )}
      </div>

      <div className="prototype-filter-card">
        <div className="row g-3 align-items-end">
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">关键词</label>
            <input
              className="form-control form-control-sm"
              placeholder="姓名/电话/微信"
            />
          </div>
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">来源渠道</label>
            <select className="form-select form-select-sm">
              <option>全部渠道</option>
            </select>
          </div>
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">意向度</label>
            <select className="form-select form-select-sm">
              <option>全部</option>
            </select>
          </div>
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">跟进状态</label>
            <select className="form-select form-select-sm">
              <option>全部状态</option>
            </select>
          </div>
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">归属销售</label>
            <select className="form-select form-select-sm">
              <option>全部销售</option>
            </select>
          </div>
          <div className="col-md-4 col-xl-2 d-flex gap-2">
            <button className="btn btn-primary btn-sm w-100">
              <i className="bi bi-search" /> 查询
            </button>
            <button className="btn btn-outline-secondary btn-sm w-100">
              重置
            </button>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <div className="table-responsive">
          <table className="table prototype-table align-middle mb-0">
            <thead>
              <tr>
                <th>
                  <input type="checkbox" />
                </th>
                <th>线索ID</th>
                <th>客户姓名</th>
                <th>联系电话</th>
                <th>来源渠道</th>
                <th>意向证书</th>
                <th>意向度</th>
                <th>跟进状态</th>
                <th>归属销售</th>
                <th>创建时间</th>
                <th>下次跟进</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {[
                [
                  "X20260329001",
                  "张三",
                  "138****5678",
                  "抖音",
                  "消操、注安",
                  "高意向",
                  "跟进中",
                  "王小明",
                ],
                [
                  "X20260329002",
                  "李四",
                  "139****1234",
                  "微信",
                  "一消",
                  "中意向",
                  "待首次联系",
                  "李丽",
                ],
                [
                  "X20260329003",
                  "王五",
                  "137****9876",
                  "视频号",
                  "应急救援员",
                  "低意向",
                  "跟进中",
                  "张伟",
                ],
              ].map((row) => (
                <tr key={row[0]}>
                  <td>
                    <input type="checkbox" />
                  </td>
                  <td>{row[0]}</td>
                  <td>
                    <a className="prototype-link">{row[1]}</a>
                  </td>
                  <td>{row[2]}</td>
                  <td>
                    <StatusTag variant="info" label={row[3]} />
                  </td>
                  <td>{row[4]}</td>
                  <td>
                    <StatusTag variant="warning" label={row[5]} />
                  </td>
                  <td>
                    <StatusTag variant="success" label={row[6]} />
                  </td>
                  <td>{row[7]}</td>
                  <td>2026-03-29 10:30</td>
                  <td>2026-03-30 10:00</td>
                  <td>
                    <div className="d-flex gap-2">
                      <button className="btn btn-primary btn-sm">跟进</button>
                      <button className="btn btn-light btn-sm">详情</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="prototype-pagination">
          <div>
            共 <strong>1,256</strong> 条记录，每页显示 20 条
          </div>
          <div className="d-flex gap-2">
            <button className="btn btn-light btn-sm" disabled>
              上一页
            </button>
            <button className="btn btn-primary btn-sm">1</button>
            <button className="btn btn-light btn-sm">2</button>
            <button className="btn btn-light btn-sm">3</button>
            <button className="btn btn-light btn-sm">下一页</button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default LeadListPage;
