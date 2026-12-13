// SPDX-License-Identifier: GPL-2.0
/*
 * Virtual-lab-only composite UVC gadget. Never use as camera firmware.
 * The descriptors, UVC control rules and frame generator are compiled from
 * the same sources as the userspace wire-format regression.
 *
 * Register the yi_uvc_dummy configfs function in an isolated VM, add it to
 * a configfs composite gadget, and explicitly write the selected dummy_udc.N
 * to that gadget's UDC attribute. No automatic UDC selection is performed.
 * Function bind refuses every controller whose gadget name is not dummy_udc.
 * The VM must not expose physical UDCs.
 * The configfs function instance directory is functions/yi_uvc_dummy.NAME;
 * link it into configs/c.1, then write the exact selected dummy_udc.N to UDC.
 * Configure the gadget's device class as ef/02/01 and max_speed as high-speed.
 * Unbind by writing an empty string to UDC before removing configfs objects.
 */
#include <linux/completion.h>
#include <linux/errno.h>
#include <linux/jiffies.h>
#include <linux/module.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/string.h>
#include <linux/usb/composite.h>
#include <linux/workqueue.h>

#include "../bulk-uvc.c"

struct yi_function {
	struct usb_function function;
	struct usb_ep *ep;
	struct usb_request *request, *ep0_request;
	struct delayed_work work;
	spinlock_t lock;
	struct completion bulk_drained, ep0_drained;
	u8 *frame;
	unsigned int control_intf, stream_intf;
	unsigned int offset, number;
	unsigned int generation, ep0_generation, request_generation;
	u8 set_selector;
	bool enabled, committed, busy, last, stopping, ep0_inflight;
};

static inline struct yi_function *to_yi(struct usb_function *f)
{
	return container_of(f, struct yi_function, function);
}

static void yi_complete(struct usb_ep *ep, struct usb_request *req)
{
	struct yi_function *y = req->context;
	unsigned long flags;
	unsigned long delay;

	spin_lock_irqsave(&y->lock, flags);
	y->busy = false;
	delay = y->last ? msecs_to_jiffies(1000 / YI_FPS) : 0;
	if (!y->stopping && y->enabled && y->committed) {
		if (y->request_generation != y->generation)
			schedule_delayed_work(&y->work, 0);
		else if (!req->status && req->actual == req->length)
			schedule_delayed_work(&y->work, delay);
		else
			y->committed = false;
	}
	/* Last access to y is the following unlock; unbind fences with lock. */
	complete_all(&y->bulk_drained);
	spin_unlock_irqrestore(&y->lock, flags);
}

static void yi_produce(struct work_struct *work)
{
	struct yi_function *y = container_of(to_delayed_work(work),
					      struct yi_function, work);
	unsigned long flags;
	unsigned int n;
	int ret;

	spin_lock_irqsave(&y->lock, flags);
	if (y->stopping || !y->enabled || !y->committed || y->busy)
		goto out;
	if (!y->offset)
		render_frame(y->frame, y->number);
	n = yi_uvc_payload(y->request->buf, y->frame, y->offset, y->number);
	y->offset += n - YI_HEADER;
	y->last = y->offset == FRAME_BYTES;
	if (y->last) {
		y->offset = 0;
		y->number++;
	}
	y->request->length = n;
	/*
	 * One request is one UVC payload. At an exact MPS multiple the ZLP
	 * terminates it even when a host submits a read larger than 512 bytes.
	 * Hosts reading exactly 512 bytes must also tolerate the ZLP.
	 */
	y->request->zero = !(n % y->ep->maxpacket);
	y->busy = true;
	y->request_generation = y->generation;
	reinit_completion(&y->bulk_drained);
	/*
	 * Queue under the state lock so disable cannot pass an in-progress
	 * submission. This module accepts dummy_udc only: its synchronous FIFO
	 * completion is limited to 64 bytes, whereas every request here is
	 * 152 or 512 bytes. Do not reuse this locking assumption on a real UDC.
	 */
	ret = usb_ep_queue(y->ep, y->request, GFP_ATOMIC);
	if (ret) {
		y->busy = false;
		y->committed = false;
		complete_all(&y->bulk_drained);
	}
out:
	spin_unlock_irqrestore(&y->lock, flags);
}

static void yi_ep0_complete(struct usb_ep *ep, struct usb_request *req)
{
	struct yi_function *y = req->context;
	unsigned long flags;
	bool valid;

	spin_lock_irqsave(&y->lock, flags);
	valid = y->set_selector && !req->status &&
		yi_uvc_accept(y->set_selector, req->buf, req->actual);
	if (y->ep0_generation != y->generation || !y->enabled || y->stopping)
		valid = false;
	if (valid && y->set_selector == YI_COMMIT && !y->committed) {
		y->offset = 0;
		y->number = 0;
		y->committed = true;
		schedule_delayed_work(&y->work, 0);
	}
	/*
	 * Invalid SET contents are available only after the OUT data stage.
	 * dummy_hcd may already have completed the status stage: no portable
	 * late STALL is claimed. Ignore the invalid value, preserving any
	 * previous valid commit; GET_CUR remains the fixed supported mode.
	 * Bad setup packets are rejected synchronously in yi_setup().
	 */
	y->ep0_inflight = false;
	complete_all(&y->ep0_drained);
	spin_unlock_irqrestore(&y->lock, flags);
}

static int yi_setup(struct usb_function *f, const struct usb_ctrlrequest *ctrl)
{
	struct yi_function *y = to_yi(f);
	struct usb_composite_dev *cdev = f->config->cdev;
	struct usb_request *req = y->ep0_request;
	struct yi_uvc_setup setup = {
		.type = ctrl->bRequestType,
		.request = ctrl->bRequest,
		.value = le16_to_cpu(ctrl->wValue),
		.index = le16_to_cpu(ctrl->wIndex),
		.length = le16_to_cpu(ctrl->wLength),
	};
	unsigned long flags;
	u8 selector;
	int n;

	spin_lock_irqsave(&y->lock, flags);
	if (y->stopping || y->ep0_inflight) {
		n = -EBUSY;
		goto out;
	}
	n = yi_uvc_stream_setup(&setup, y->stream_intf, req->buf, &selector);
	if (n < 0) {
		n = -EOPNOTSUPP;
		goto out;
	}
	y->set_selector = selector;
	y->ep0_generation = y->generation;
	y->ep0_inflight = true;
	reinit_completion(&y->ep0_drained);
	/*
	 * composite_setup() delegates here and returns our result without
	 * queueing cdev->req. This private request and buffer belong solely to
	 * this function, for GET as well as SET. dummy_udc does not synchronously
	 * complete EP0 in queue: its immediate FIFO path requires ep->desc,
	 * which is NULL for EP0. The lock serializes queue against unbind.
	 */
	req->length = n;
	req->zero = (setup.type & USB_DIR_IN) && n < setup.length;
	n = usb_ep_queue(cdev->gadget->ep0, req, GFP_ATOMIC);
	if (n < 0) {
		y->ep0_inflight = false;
		complete_all(&y->ep0_drained);
	}
out:
	spin_unlock_irqrestore(&y->lock, flags);
	return n;
}

static void yi_disable(struct usb_function *f)
{
	struct yi_function *y = to_yi(f);
	unsigned long flags;
	bool enabled;

	spin_lock_irqsave(&y->lock, flags);
	enabled = y->enabled;
	y->enabled = false;
	y->committed = false;
	y->generation++;
	y->offset = 0;
	y->number = 0;
	spin_unlock_irqrestore(&y->lock, flags);
	cancel_delayed_work(&y->work);
	if (enabled)
		usb_ep_disable(y->ep);
}

static int yi_set_alt(struct usb_function *f, unsigned int intf, unsigned int alt)
{
	struct yi_function *y = to_yi(f);
	struct usb_composite_dev *cdev = f->config->cdev;
	unsigned long flags;
	int ret;

	if (alt || (intf != y->control_intf && intf != y->stream_intf))
		return -EINVAL;
	if (intf == y->control_intf)
		return 0;
	yi_disable(f);
	ret = config_ep_by_speed(cdev->gadget, f, y->ep);
	if (ret)
		return ret;
	ret = usb_ep_enable(y->ep);
	if (ret)
		return ret;
	spin_lock_irqsave(&y->lock, flags);
	y->enabled = true;
	spin_unlock_irqrestore(&y->lock, flags);
	return 0;
}

static int yi_bind_function(struct usb_configuration *c, struct usb_function *f)
{
	struct yi_function *y = to_yi(f);
	struct usb_endpoint_descriptor ep = {
		.bLength = USB_DT_ENDPOINT_SIZE,
		.bDescriptorType = USB_DT_ENDPOINT,
		.bEndpointAddress = USB_DIR_IN,
		.bmAttributes = USB_ENDPOINT_XFER_BULK,
		.wMaxPacketSize = cpu_to_le16(64),
	};
	u8 fs[YI_DESCRIPTOR_BYTES], hs[YI_DESCRIPTOR_BYTES];
	struct usb_descriptor_header *fs_list[12], *hs_list[12];
	unsigned int i, offset;
	int ret;

	if (!c->cdev->gadget->name ||
	    strcmp(c->cdev->gadget->name, "dummy_udc"))
		return -ENODEV;
	/* A configfs function may be bound again after a completed unbind. */
	y->stopping = false;
	ret = usb_interface_id(c, f);
	if (ret < 0)
		return ret;
	y->control_intf = ret;
	ret = usb_interface_id(c, f);
	if (ret < 0)
		return ret;
	y->stream_intf = ret;
	y->ep = usb_ep_autoconfig(c->cdev->gadget, &ep);
	if (!y->ep)
		return -ENODEV;
	yi_uvc_descriptors(fs, y->control_intf, y->stream_intf,
			   ep.bEndpointAddress, 64);
	yi_uvc_descriptors(hs, y->control_intf, y->stream_intf,
			   ep.bEndpointAddress, 512);
	for (i = 0, offset = 0; offset < sizeof(fs) && i < 11; i++) {
		fs_list[i] = (void *)(fs + offset);
		hs_list[i] = (void *)(hs + offset);
		offset += fs[offset];
	}
	if (offset != sizeof(fs) || i != 11)
		return -EINVAL;
	fs_list[i] = NULL;
	hs_list[i] = NULL;
	ret = usb_assign_descriptors(f, fs_list, hs_list, NULL, NULL);
	if (ret)
		return ret;
	y->frame = kmalloc(FRAME_BYTES, GFP_KERNEL);
	y->request = usb_ep_alloc_request(y->ep, GFP_KERNEL);
	y->ep0_request = usb_ep_alloc_request(c->cdev->gadget->ep0, GFP_KERNEL);
	if (y->request)
		y->request->buf = NULL;
	if (y->ep0_request)
		y->ep0_request->buf = NULL;
	if (!y->frame || !y->request || !y->ep0_request) {
		ret = -ENOMEM;
		goto fail;
	}
	y->request->buf = kmalloc(YI_PAYLOAD, GFP_KERNEL);
	y->ep0_request->buf = kmalloc(YI_PROBE_BYTES, GFP_KERNEL);
	if (!y->request->buf || !y->ep0_request->buf) {
		ret = -ENOMEM;
		goto fail;
	}
	y->request->context = y;
	y->request->complete = yi_complete;
	y->ep0_request->context = y;
	y->ep0_request->complete = yi_ep0_complete;
	return 0;
fail:
	if (y->ep0_request) {
		kfree(y->ep0_request->buf);
		usb_ep_free_request(c->cdev->gadget->ep0, y->ep0_request);
		y->ep0_request = NULL;
	}
	if (y->request) {
		kfree(y->request->buf);
		usb_ep_free_request(y->ep, y->request);
		y->request = NULL;
	}
	kfree(y->frame);
	y->frame = NULL;
	usb_free_all_descriptors(f);
	return ret;
}

static void yi_unbind_function(struct usb_configuration *c, struct usb_function *f)
{
	struct yi_function *y = to_yi(f);
	struct usb_composite_dev *cdev = c->cdev;
	unsigned long flags;
	bool ep0_inflight;

	spin_lock_irqsave(&y->lock, flags);
	y->stopping = true;
	spin_unlock_irqrestore(&y->lock, flags);
	yi_disable(f);
	cancel_delayed_work_sync(&y->work);
	spin_lock_irqsave(&y->lock, flags);
	ep0_inflight = y->ep0_inflight;
	spin_unlock_irqrestore(&y->lock, flags);
	if (ep0_inflight)
		usb_ep_dequeue(cdev->gadget->ep0, y->ep0_request);
	/*
	 * disable/dequeue need not wait for a request already removed from a
	 * dummy_hcd queue by another CPU. Only unbind may sleep for callbacks.
	 * Taking lock after the completions fences their final unlock.
	 */
	wait_for_completion(&y->bulk_drained);
	wait_for_completion(&y->ep0_drained);
	spin_lock_irqsave(&y->lock, flags);
	spin_unlock_irqrestore(&y->lock, flags);
	kfree(y->ep0_request->buf);
	usb_ep_free_request(cdev->gadget->ep0, y->ep0_request);
	y->ep0_request = NULL;
	kfree(y->request->buf);
	usb_ep_free_request(y->ep, y->request);
	y->request = NULL;
	kfree(y->frame);
	y->frame = NULL;
	usb_free_all_descriptors(f);
}

static void yi_free_function(struct usb_function *f)
{
	kfree(to_yi(f));
}

static struct usb_function *yi_alloc_function(struct usb_function_instance *fi)
{
	struct yi_function *y = kzalloc(sizeof(*y), GFP_KERNEL);

	if (!y)
		return ERR_PTR(-ENOMEM);
	spin_lock_init(&y->lock);
	init_completion(&y->bulk_drained);
	complete_all(&y->bulk_drained);
	init_completion(&y->ep0_drained);
	complete_all(&y->ep0_drained);
	INIT_DELAYED_WORK(&y->work, yi_produce);
	y->function.name = "yi-bulk-uvc";
	y->function.bind = yi_bind_function;
	y->function.unbind = yi_unbind_function;
	y->function.set_alt = yi_set_alt;
	y->function.disable = yi_disable;
	y->function.setup = yi_setup;
	y->function.free_func = yi_free_function;
	return &y->function;
}

static void yi_free_instance(struct usb_function_instance *fi)
{
	kfree(fi);
}

static void yi_instance_release(struct config_item *item)
{
	struct usb_function_instance *fi =
		container_of(to_config_group(item), struct usb_function_instance, group);

	usb_put_function_instance(fi);
}

static struct configfs_item_operations yi_item_ops = {
	.release = yi_instance_release,
};

static const struct config_item_type yi_instance_type = {
	.ct_item_ops = &yi_item_ops,
	.ct_owner = THIS_MODULE,
};

static struct usb_function_instance *yi_alloc_instance(void)
{
	struct usb_function_instance *fi = kzalloc(sizeof(*fi), GFP_KERNEL);

	if (!fi)
		return ERR_PTR(-ENOMEM);
	fi->free_func_inst = yi_free_instance;
	config_group_init_type_name(&fi->group, "", &yi_instance_type);
	return fi;
}

DECLARE_USB_FUNCTION_INIT(yi_uvc_dummy, yi_alloc_instance, yi_alloc_function);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Synthetic bulk UVC for explicitly selected dummy UDC only");
