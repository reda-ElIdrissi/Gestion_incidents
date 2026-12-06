import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from app_incidents.models import Incident, Profil


class IncidentConsumer(AsyncWebsocketConsumer):
    GROUP_NAME = 'incidents_map'

    async def connect(self):
        await self.channel_layer.group_add(self.GROUP_NAME, self.channel_name)
        await self.accept()
        data = await self.get_initial_data()
        await self.send(text_data=json.dumps({'type': 'initial', **data}))

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.GROUP_NAME, self.channel_name)

    async def receive(self, text_data):
        try:
            msg = json.loads(text_data)
            if msg.get('type') == 'ping':
                await self.send(text_data=json.dumps({'type': 'pong'}))
        except Exception:
            pass

    async def incidents_update(self, event):
        await self.send(text_data=json.dumps({
            'type':        'incidents_update',
            'incidents':   event['incidents'],
            'techniciens': event.get('techniciens', []),
            'timestamp':   event['timestamp'],
        }))

    async def incident_nouveau(self, event):
        await self.send(text_data=json.dumps({
            'type':     'incident_nouveau',
            'incident': event['incident'],
        }))

    async def incident_statut(self, event):
        await self.send(text_data=json.dumps({
            'type':           'incident_statut',
            'id':             event['id'],
            'statut':         event['statut'],
            'statut_display': event['statut_display'],
        }))

    async def position_update(self, event):
        await self.send(text_data=json.dumps({
            'type':       'position_update',
            'technicien': event['technicien'],
        }))

    @database_sync_to_async
    def get_initial_data(self):
        incidents = []
        for inc in Incident.objects.exclude(statut='cloture').select_related('zone', 'technicien_assigne'):
            incidents.append({
                'id':       inc.pk,
                'titre':    inc.titre,
                'priorite': inc.priorite,
                'statut':   inc.statut,
                'statut_display': inc.get_statut_display(),
                'lat':      inc.latitude,
                'lng':      inc.longitude,
                'adresse':  inc.adresse,
                'color':    inc.priorite_color,
                'cree_le':  inc.cree_le.strftime('%d/%m/%Y %H:%M'),
                'technicien': inc.technicien_assigne.get_full_name() if inc.technicien_assigne else '',
            })

        techniciens = []
        for p in Profil.objects.filter(role='technicien').select_related('user', 'zone'):
            if p.latitude and p.longitude:
                techniciens.append({
                    'id':         p.user.pk,
                    'nom':        p.user.get_full_name() or p.user.username,
                    'specialite': p.get_specialite_display() if p.specialite else '',
                    'zone':       p.zone.nom if p.zone else '',
                    'disponible': p.disponible,
                    'lat':        p.latitude,
                    'lng':        p.longitude,
                })

        return {'incidents': incidents, 'techniciens': techniciens}