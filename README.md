# 野生动物追踪与研究系统

生态学家、野外考察队员和数据分析师共同追踪野生动物活动轨迹，记录行为观测数据，分析种群迁徙规律后按研究周期汇总报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 物种登记 | `species_register` | 物种档案 | 物种名称、保护等级、分布区域 |
| 追踪设备 | `tracking_device` | 设备档案 | 设备编号、设备类型、佩戴对象 |
| 位置记录 | `location_record` | 位置数据 | 设备编号、经纬度、海拔高度 |
| 行为观测 | `behavior_observe` | 观测记录 | 观测对象、行为类型、起止时间 |
| 栖息地调查 | `habitat_survey` | 调查数据 | 调查区域、植被类型、水源距离 |
| 种群普查 | `population_census` | 普查记录 | 普查区域、目标物种、调查方法 |
| 迁徙路线 | `migration_track` | 迁徙路径 | 追踪个体、起点区域、途经区域 |
| 救护记录 | `rescue_record` | 救护档案 | 救护对象、发现地点、伤病情況 |
| 遗传样本 | `genetic_sample` | 样本档案 | 样本编号、来源个体、样本类型 |
| 巡护记录 | `patrol_record` | 巡护日志 | 巡护路线、巡护人员、发现情况 |
| 影像档案 | `photo_archive` | 影像记录 | 拍摄对象、拍摄地点、影像类型 |
| 研究成果 | `research_output` | 研究产出 | 成果标题、研究主题、作者团队 |
| 威胁评估 | `threat_assessment` | 评估报告 | 评估对象、威胁类别、威胁程度 |
| 装备管理 | `equipment_mgmt` | 装备档案 | 装备名称、装备类型、购入日期 |
| 公众宣教 | `public_education` | 宣教资料 | 资料名称、宣教主题、目标受众 |
| 合作项目 | `cooperation_project` | 项目档案 | 项目名称、合作机构、项目周期 |
| 数据分析 | `data_analysis` | 分析记录 | 分析主题、数据来源、分析方法 |
| 年度总结 | `annual_summary` | 总结报告 | 报告年份、覆盖物种、主要发现 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 样本检测转交（专项动线）

遗传样本的检测组转交是独立领域，前端入口为侧边栏「样本检测转交」（路由 `/sample-transfer`），
遗传样本工作台页头也有「样本检测转交入口」按钮；救护记录工作台内嵌「放归前检测核验闸门」面板。
后端领域服务 `app/services/sample_transfer.py` + 路由 `app/routers/sample_transfer.py`，
领域数据持久化在 SQLite `domain_state` 表（key=`sample_transfer`），开场场景见 `app/transfer_seed.py`。

核心原则：**冷藏箱签收与箱内样本交接分两条链留痕**。箱子由甲组从运输员处签收的记录只追加、
不改写；样本支经「交件处签号交件 → 检测台收件确认」形成唯一的**检测归属回执**，
每支样本只允许一个检测组确认接收。

主要接口（前缀 `/api/sample-transfer`）：

| 接口 | 说明 |
| --- | --- |
| `GET /state` | 整份场景：箱、样本、交件单、冲突、回执、结果、核验与各组资格名单 |
| `POST /reset` | 恢复 S23/S24 开场种子（供重复演示/验收） |
| `GET /boxes/{id}`、`GET /samples/{code}` | 箱链与样本完整流转（交件单/领取/冲突/回执/结果/核验） |
| `POST /samples/{code}/claims` | 检测组从交接页发起领取；存在他组未闭合交件时登记冲突而非转移归属 |
| `POST /handovers/{hoId}/confirm` | 交件目标检测台传回收件确认，生成检测归属回执（唯一归属） |
| `POST /handovers/{hoId}/return` | 检测台确认未收件并实际交还，原交件单保留，他组可沿原转交领取 |
| `POST /samples/{code}/results` | 仅当前归属组可提交检测结果，否则返回 `NOT_OWNER`/`RESULT_BLOCKED_NOT_RECEIVED` |
| `POST /samples/{code}/seal-supplements`、`/seal-recheck` | 缺封签样本保留待核、登记补证、复核；封签非完整时不可领取/验收 |
| `POST /samples/{code}/identity-confirm`、`/verdicts` | 样本台确认样本属于随样携带的救护个体，并交回合格/不合格核验 |
| `GET /trace?individual=丹顶鹤%23ZL023` | 按救护个体查样本最终由哪个检测组接收 |
| `GET /release-board` | 各救护个体的放归闸门：真实接收组、检测结果、身份确认、合格核验 |
| `GET /duplicate-check?group=B[&box_id=...]` | 接下一箱时跨箱核对，列出已被他组接收、不可重复索取的支 |

放归拦截集成在 `RescueRecordService` 的「确认放归」动作中：`丹顶鹤#ZL023`（rescue#7）的
核验样本 S23 必须同时具备「检测组真实接收回执 + 样本台个体确认 + 本次合格核验」才放行，
成功后救护记录写入 `放归回执`（含实际检测归属组、归属回执号、检测/核验单号与箱签收留存）。
S24（`丹顶鹤#ZL024`，缺封签）的待核状态或无权组确认均不能代替 S23 的结果解除拦截。

标准验收动线：① 开场甲已签收 `LX-20261202-01`、S23 交件待甲台确认、S24 缺封签；
② 乙在交接页领取 S23 → 冲突登记，乙提交结果被阻断；③ 甲台「确认未收件并实际交还」
（HO-20261202-001 保留可核实）；④ 乙沿原转交领取，取得 `DG-RC-S23-B-001`；
⑤ 乙提交检测结果 `TR-S23-001`；⑥ 样本台确认 S23 属于 `丹顶鹤#ZL023` 并交回合格核验
`VF-S23-001`；⑦ 值班医生在救护工作台确认放归，放归回执检测归属为实验组乙。
另一条分支：甲台直接确认收件，则 S23 唯一归属甲，乙的领取/结果全部被拒，放归回执归属甲。

仓库附带标准库验收脚本 `backend/verify_transfer_scenario.py`（57 项断言，覆盖上述两条分支与全部拦截规则）：
先启动后端（`cd backend && ./run.sh`，默认 8000 端口、首次运行自动播种场景），
再执行 `BASE=http://127.0.0.1:8000 python3 backend/verify_transfer_scenario.py`。
脚本会先调用 `/api/sample-transfer/reset` 恢复开场种子，可重复运行。

