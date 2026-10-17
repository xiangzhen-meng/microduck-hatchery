"""Training HTTP transport; all validation and process ownership live in services."""
def dispatch_training(handler, parts):
    service = handler.server.services['training']
    if parts == ['api', 'v1', 'training', 'devices'] and handler.command == 'GET':
        handler.reply(service.devices()); return True
    if parts == ['api', 'v1', 'training', 'jobs'] and handler.command == 'GET':
        handler.reply(service.list()); return True
    if parts[:3] != ['api', 'v1', 'workspaces'] or len(parts) < 5 or parts[4] != 'training':
        return False
    wid, tail = parts[3], parts[5:]
    if tail == ['preflight'] and handler.command == 'POST':
        handler.reply(service.public(dict(service.preflight(wid, handler.body()), status='ready'))); return True
    if tail == ['jobs'] and handler.command == 'POST':
        handler.reply(service.create(wid, handler.body()), 201); return True
    if len(tail) == 3 and tail[0] == 'jobs':
        jid, action = tail[1:]
        if action == 'stop' and handler.command == 'POST':
            handler.body(); handler.reply(service.stop(wid, jid)); return True
        if action == 'record' and handler.command == 'POST':
            handler.reply(service.bind(wid, jid, handler.body())); return True
        if action == 'log' and handler.command == 'GET':
            handler.reply(service.log(wid, jid)); return True
    return False
