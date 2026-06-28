### Elasticsearch 查询平台（es-query-flask）

项目描述： 基于 Flask 的 Elasticsearch 查询平台，提供可视化的日志检索和系统异常查询功能。支持多环境配置、预定义查询类型、SQL 查询模式、钉钉告警输出，通过 Web 界面实现 Elasticsearch 数据的快速检索与展示。

技术栈：

- Python 3 / Flask / Elasticsearch Python Client
- SQLite / PyYAML / httpx
- 多环境配置管理 / 预定义查询类型
- 钉钉告警集成 / SQL 查询支持
- CSV/JSON 数据导出
  核心职责：

1. 平台架构设计与实现
   - 基于 Flask 搭建 Web 服务，提供可视化查询界面
   - 设计多环境配置管理（dev/test/prod），支持动态配置切换
   - 实现 ES 查询处理器，支持直接查询和 SQL 查询双模式
2. 查询功能开发
   - 实现系统异常查询（Exception 排除 BusinessException）
   - 开发聚合统计功能（按应用分组统计异常数量）
   - 实现时间范围预设（5 分钟/15 分钟/1 小时/24 小时/7 天/30 天等）
   - 支持索引覆盖、开始/结束时间手动配置
3. 数据管理与导出
   - SQLite 中间表管理，查询结果缓存
   - 支持 CSV/JSON 多格式导出
   - integrated\_query\_processor 统一查询处理器，封装完整工作流
4. 告警系统集成
   - 钉钉告警集成（dingding\_alert.py）
   - 告警阈值配置、冷却时间控制
   - 支持多种告警输出模式（console、dingding\_base、both）

项目成果：

- 支持多环境 ES 集群查询（dev/test/prod）
- 预定义系统异常查询，降低排查成本
- 双查询模式：直接查询 + SQL 查询，灵活易用
- 钉钉告警集成，实时感知应用异常
  说明：
- 代码结构清晰，各模块职责单一，配置与代码分离，易于维护和扩展

