# 驻枪 · 公用充电位停占复核

停车库值班员把充电枪会话、闸机证据和维修时段对齐，主管用计量分段结果复核一笔内部停占费退款。全部样例单据和收费均为合成数据。

石闸公用停车库有东、西两个出入口和 12 个慢充位，白班四人。旧流程在电子表格中把枪机费用单和闸机截图逐项对齐。带电暂停常被误当作停占，负载自检混入用户曲线，缺测段会被手工补零。值班员从车位控制器、分时表计和库区闸机取得记录。本服务保存证据、重算停占时段，账务方使用主管签发的退款回执。

## 模块和权限

| 角色 | API 任务 | 权限 |
|---|---|---|
| operator | 会话、闸机凭据、抄表批次、申诉 | 登记、查看、提交分段 |
| admin | 车位清单、维修日历、费用回执、审计 | 登记设备与维修，独立于申诉登记员签发 |
| viewer | 业务证据和已签回执 | 只读 |

- 场库交接校验同一充电位的时段排他性及闸机时间覆盖。
- 抄表按 5 分钟窗保存功耗和 CP 有效秒数，接受原始读数重送。导出批次中任意读数冲突时整批回滚。
- 维修日历记录负载自检或表计维护。与维修相交的整个计量窗从拟合和停占分钟中剔除。
- 分段任务使用 PostgreSQL 队列及独立 worker，带证据版本和输入摘要。新增维修时段会作废先前分段。
- 申诉按单据签发一次。签发使用当前证据版本，成功后封存会话证据。

### 退款的更正单

单据签发后才查出一段功耗实际来自负载自检时，不再改原回执，而是另立更正单。

- `POST /idle-disputes/{reference}/corrections` 由操作员登记自检窗（`service_ref`、起止、类别）。更正单须在原签发后进行。
- 重新拟合时剔除本单自检窗以及本申诉历次已签更正单确认过的自检窗触及的整个计量窗，用剩余读数重新拟合停占。剩余读数分不开（可分离样本不足）时更正单置为 `held`，留待人工处理，不能签发。
- 两张更正单可先后签发；每次签发按新的已确认自检与累计已退金额重算。若拟合依据（已确认自检集合或证据版本）在排队后变化，则退回 `pending` 重新分析，复核依据变了就退回重审。
- `POST /corrections/{reference}/fee-decision` 由与申诉登记员不同的主管签发。签发只补“应退额超过累计已退”的部分；自检窗在签发时一并写入维修日历生效。签发重复提交不重复出账，返回原补退回执（`GET /corrections/{reference}/fee-decision`）。原回执仍可按编号查询。

## 一班的操作

1. 08:27 东口入库票 `E-0827` 进入东库。
2. 08:30 车辆接入 `SL-A03`，充电收据编号 `RECEIPT-8340`。
3. 08:35 至 08:40 的低电量功耗发生在最后一次主动充电前，作为充电暂停保留。
4. 09:00 至 09:05 维护班在同一枪执行负载自检 `LOAD-0900`。
5. 09:30 拔枪。09:36 离场票 `X-0936` 出库。
6. 09:42 复核员按 `lane-a03-0830.csv` 导入 12 个窗，与两张闸票对齐。
7. 09:51 复核员登记 `CASE-8340`，待复核收费为 35 分钟，提交模型分段。
8. 10:00 主管复核 25 分钟有据停占和 5 分钟自检，按 16 分/分钟签 160 分退款。

演示环境预置以上会话、闸票、读数、日历和未签申诉。用同一会话反复提交分段会返回当前作业；追加相关的维修时段后需重新分段。回执签发后可以按编号查询。

## 运行

```sh
cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

`docker compose port gateway 80` 返回网关端口。`GET /health` 为连通检查，`GET /openapi.json` 为 API 契约。认证使用 `POST /auth/login`，字段为 `username` 和 `password`。后续请求带上 `Authorization: Bearer <access_token>`。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-wangxu-demo`、`operator-wangxu-demo`、`viewer-wangxu-demo`。

- `GET /sessions/PLUG-0830/evidence` 查看闸机证据、计量覆盖和维修标注。
- `POST /sessions/PLUG-0830/segmentation` 获取作业编号，用 `GET /jobs/{id}` 查看分析回执。
- `GET /idle-disputes/CASE-8340` 查看申诉状态。
- 以管理员身份调用 `POST /idle-disputes/CASE-8340/fee-decision`，传入 `analysis_job` 和 `rationale`。
- 签发后发现自检：操作员 `POST /idle-disputes/CASE-8340/corrections` 登记更正单，`GET /idle-disputes/CASE-8340/corrections` 查看更正单与累计已退；主管 `POST /corrections/{correction_ref}/fee-decision` 签发补退。

| 运行部件 | 职责 |
|---|---|
| Python 3.12 / FastAPI | API、角色授权、退款回执 |
| NumPy / scikit-learn | 功率混合模型与模型证据 |
| PostgreSQL | 计量、申诉、作业信息及持久化 |
| Redis | worker 健康心跳 |
| Nginx | API 网关 |
| Docker Compose | 五服务管理及健康检查 |

`.env.example` 定义端口、数据库密码、应用身份及 JWT 签名密钥。对外部署前给各账户和服务设置独立凭证，通过 `DEMO_ADMIN_PASSWORD`、`DEMO_OPERATOR_PASSWORD`、`DEMO_VIEWER_PASSWORD` 可在初次应用 seed 时覆盖演示密码。关闭初始演示数据使用 `SEED_DEMO=false`。本机开发可在 `backend/` 使用 Python 3.12 安装 `requirements.txt`，设置 Docker 中同名的 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`PROJECT_ID` 后运行 `uvicorn main:app`，在另一终端启动 `python -m core.queue_worker`。开发数据库和 Redis 也可直接用 Compose 提供。

## 模型和目录

每个完整计量窗输入为 `log(1+平均kW)` 和 `CP有效秒数/300`。worker 用随机种子 21 拟合两个对角协方差高斯成分，按成分平均功率从低到高标为停占和充电。后验不足 0.85 的窗给出不确定标记。最后一个明确充电窗之后，两窗及以上相邻明确停占构成费用依据。低功率读数过于单一时难以分辨实际工况。样本变异不足、成分分离失败或有效窗不足时任务停止，保留原始证据待人工处理。审签保留计量摘要、输出作业 ID 及证据版本；金额仅为当前样例费率下的整数分退款。

`backend/core/` 为基础设施，`backend/domain/` 含场库、摄取、模型和签发模块，`backend/migrations/` 定义业务表。连接器和维修类别枚举定义于 `domain/contracts.py`，字段约束同时见迁移 010 和 020。证据状态由 `domain/interval_evidence.py` 生成，模型分类和费用依据见 `domain/power_mixture.py` 与 `domain/tail_policy.py`。

MIT License，见 [LICENSE](LICENSE)。
