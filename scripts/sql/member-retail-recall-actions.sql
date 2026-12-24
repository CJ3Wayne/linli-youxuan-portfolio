-- 召回执行回执表：动作计划由 mr_fct_recall_list 导出，回填只更新同一 action_id。
CREATE TABLE IF NOT EXISTS raw_ext.recall_actions (
    action_id varchar(64) PRIMARY KEY,
    member_id varchar(64) NOT NULL,
    snapshot_date date NOT NULL,
    assigned_date date NOT NULL,
    owner_name varchar(128) NOT NULL,
    contacted_at timestamp NULL,
    status varchar(20) NOT NULL,
    result varchar(20) NULL,
    notes text NULL,
    created_at timestamp NOT NULL DEFAULT now(),
    updated_at timestamp NOT NULL DEFAULT now(),
    CONSTRAINT recall_actions_status_ck CHECK (status IN ('待联系','已联系','观察中','已完成','已取消')),
    CONSTRAINT recall_actions_result_ck CHECK (result IS NULL OR result IN ('已购','未购','拒绝','无回应','无效联系方式')),
    CONSTRAINT recall_actions_contact_order_ck CHECK (contacted_at IS NULL OR contacted_at::date >= assigned_date)
);

CREATE INDEX IF NOT EXISTS idx_recall_actions_member_snapshot
  ON raw_ext.recall_actions (member_id, snapshot_date);
