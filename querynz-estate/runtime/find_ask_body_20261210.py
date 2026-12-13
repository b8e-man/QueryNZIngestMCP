import hashlib, os
target = '65a787c841367d352d3448fc47eed0b4cc9b9eb7c5a1c82354962bbc8ac67ea4'
for root in ['/opt/data/qnz-mcp/channel/attachments', '/opt/data/qnz-mcp/channel/bodies']:
    for fn in os.listdir(root):
        p = os.path.join(root, fn)
        if os.path.isfile(p):
            with open(p, 'rb') as f:
                h = hashlib.sha256(f.read()).hexdigest()
            if h == target:
                print('FOUND', p)
                with open(p) as f:
                    print(f.read())
