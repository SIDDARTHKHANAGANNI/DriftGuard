from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('workspaces',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('users',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('workspace_id', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)

    op.create_table('models',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('workspace_id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('version', sa.String(length=100), nullable=False),
        sa.Column('task_type', sa.String(length=32), nullable=False),
        sa.Column('feature_schema', sa.JSON(), nullable=False),
        sa.Column('baseline_stats', sa.JSON(), nullable=False),
        sa.Column('api_key_hash', sa.String(length=64), nullable=False),
        sa.Column('api_key_prefix', sa.String(length=16), nullable=False),
        sa.Column('window_size', sa.Integer(), nullable=False),
        sa.Column('check_interval_minutes', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'name', 'version', name='uq_model_version')
    )
    op.create_index(op.f('ix_models_api_key_hash'), 'models', ['api_key_hash'], unique=True)
    op.create_index(op.f('ix_models_workspace_id'), 'models', ['workspace_id'], unique=False)

    op.create_table('baseline_datasets',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('stats', sa.JSON(), nullable=False),
        sa.Column('sample_size', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_baseline_datasets_model_id'), 'baseline_datasets', ['model_id'], unique=False)

    op.create_table('prediction_logs',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('features', sa.JSON(), nullable=False),
        sa.Column('prediction', sa.Float(), nullable=True),
        sa.Column('prediction_proba', sa.Float(), nullable=True),
        sa.Column('request_id', sa.String(length=128), nullable=False),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('model_id', 'request_id', name='uq_prediction_request')
    )
    op.create_index('ix_prediction_model_ts', 'prediction_logs', ['model_id', 'ts'], unique=False)
    op.create_index(op.f('ix_prediction_logs_model_id'), 'prediction_logs', ['model_id'], unique=False)

    op.create_table('ground_truths',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('request_id', sa.String(length=128), nullable=False),
        sa.Column('label', sa.Float(), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('model_id', 'request_id', name='uq_ground_truth_request')
    )
    op.create_index(op.f('ix_ground_truths_model_id'), 'ground_truths', ['model_id'], unique=False)
    op.create_index(op.f('ix_ground_truths_request_id'), 'ground_truths', ['request_id'], unique=False)

    op.create_table('drift_reports',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('window_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('window_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('feature_results', sa.JSON(), nullable=False),
        sa.Column('overall_score', sa.Float(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_drift_model_window', 'drift_reports', ['model_id', 'window_end'], unique=False)
    op.create_index(op.f('ix_drift_reports_model_id'), 'drift_reports', ['model_id'], unique=False)

    op.create_table('metric_snapshots',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('metric_name', sa.String(length=100), nullable=False),
        sa.Column('value', sa.Float(), nullable=False),
        sa.Column('window_start', sa.DateTime(timezone=True), nullable=True),
        sa.Column('window_end', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sample_size', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_metric_model_ts', 'metric_snapshots', ['model_id', 'ts'], unique=False)
    op.create_index(op.f('ix_metric_snapshots_model_id'), 'metric_snapshots', ['model_id'], unique=False)

    op.create_table('alert_rules',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('metric', sa.String(length=100), nullable=False),
        sa.Column('operator', sa.String(length=10), nullable=False),
        sa.Column('threshold', sa.Float(), nullable=False),
        sa.Column('channel', sa.String(length=32), nullable=False),
        sa.Column('webhook_url', sa.String(length=500), nullable=True),
        sa.Column('email', sa.String(length=320), nullable=True),
        sa.Column('cooldown_minutes', sa.Integer(), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_alert_rules_model_id'), 'alert_rules', ['model_id'], unique=False)

    op.create_table('alert_events',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('rule_id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('detail', sa.Text(), nullable=False),
        sa.Column('severity', sa.String(length=16), nullable=False),
        sa.Column('resolved', sa.Boolean(), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.ForeignKeyConstraint(['rule_id'], ['alert_rules.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_alert_event_rule_ts', 'alert_events', ['rule_id', 'ts'], unique=False)
    op.create_index(op.f('ix_alert_events_model_id'), 'alert_events', ['model_id'], unique=False)
    op.create_index(op.f('ix_alert_events_rule_id'), 'alert_events', ['rule_id'], unique=False)

    op.create_table('retrain_recommendations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('action', sa.String(length=32), nullable=False),
        sa.Column('reasoning', sa.Text(), nullable=False),
        sa.Column('severity', sa.String(length=16), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(['model_id'], ['models.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_retrain_model_ts', 'retrain_recommendations', ['model_id', 'ts'], unique=False)
    op.create_index(op.f('ix_retrain_recommendations_model_id'), 'retrain_recommendations', ['model_id'], unique=False)


def downgrade() -> None:
    op.drop_table('retrain_recommendations')
    op.drop_table('alert_events')
    op.drop_table('alert_rules')
    op.drop_table('metric_snapshots')
    op.drop_table('drift_reports')
    op.drop_table('ground_truths')
    op.drop_table('prediction_logs')
    op.drop_table('baseline_datasets')
    op.drop_table('models')
    op.drop_table('users')
    op.drop_table('workspaces')
