// Credentials are read inside the container and never included in command arguments.
const connection = new Mongo('mongodb://mongo:27017/?directConnection=true');
const admin = connection.getDB('admin');
admin.auth(process.env.MONGO_INITDB_ROOT_USERNAME, process.env.MONGO_INITDB_ROOT_PASSWORD);
let status;
try { status = admin.runCommand({replSetGetStatus: 1}); }
catch (error) { if (error.code !== 94) throw error; status = {code: 94}; }
if (status.code === 94) {
    const result = admin.runCommand({replSetInitiate: {_id: 'rs0', members: [{_id: 0, host: 'mongo:27017'}]}});
    if (!result.ok) throw new Error('REPLICA_INIT_FAILED');
} else if (!status.ok) throw new Error('REPLICA_STATUS_FAILED');
let ready = false;
for (let i = 0; i < 90; i++) {
    if (admin.runCommand({hello: 1}).isWritablePrimary) { ready = true; break; }
    sleep(1000);
}
if (!ready) throw new Error('REPLICA_PRIMARY_NOT_READY');
print('Mongo replica set ready');
